from collections import Counter, defaultdict

from ai.belief_state import (
    Cell,
    Feedback,
    Layout,
    Shot,
    predict_feedback,
    compatible_layouts,
    sample_layouts,
)
from random import Random
from ai.random_policy import choose_random_shot
from config import BOARD_SIZE, FLEET


def _rank_cells(
    layouts: tuple[Layout, ...],
    tried: frozenset[Cell],
) -> list[Cell]:
    counts = Counter(
        cell
        for layout in layouts
        for ship in layout
        for cell in ship
        if cell not in tried
    )
    return sorted(counts, key=lambda cell: (-counts[cell], cell))


def _expected_cost(
    cell: Cell,
    layouts: tuple[Layout, ...],
    tried: frozenset[Cell],
    depth: int,
    candidate_limit: int,
) -> float:
    groups: dict[Feedback, list[Layout]] = defaultdict(list)
    previously_shot = set(tried)
    for layout in layouts:
        feedback = predict_feedback(layout, cell, previously_shot)
        groups[feedback].append(layout)

    next_tried = tried | {cell}
    return 1.0 + sum(
        len(group) / len(layouts)
        * _remaining_cost(tuple(group), next_tried, depth, candidate_limit)
        for group in groups.values()
    )


def _remaining_cost(
    layouts: tuple[Layout, ...],
    tried: frozenset[Cell],
    depth: int,
    candidate_limit: int,
) -> float:
    ranked = _rank_cells(layouts, tried)
    if not ranked:
        return 0.0

    if depth == 0:
        return _expected_cost(ranked[0], layouts, tried, 0, candidate_limit)

    return min(
        _expected_cost(cell, layouts, tried, depth - 1, candidate_limit)
        for cell in ranked[:candidate_limit]
    )


def rank_shots(
    layouts: tuple[Layout, ...],
    tried: frozenset[Cell],
    *,
    depth: int = 2,
    candidate_limit: int = 6,
) -> list[tuple[Cell, float]]:
    """Return shortlisted shots in ascending order of expected total cost."""
    if not layouts:
        raise ValueError("At least one compatible fleet layout is required.")
    if depth < 1 or candidate_limit < 1:
        raise ValueError("Depth and candidate limit must be positive.")

    scored = [
        (cell, _expected_cost(cell, layouts, tried, depth - 1, candidate_limit))
        for cell in _rank_cells(layouts, tried)[:candidate_limit]
    ]
    return sorted(scored, key=lambda shot: (shot[1], shot[0]))


class ExpectimaxPolicy:
    def __init__(
        self,
        *,
        depth: int = 2,
        sample_size: int = 32,
        candidate_limit: int = 6,
    ) -> None:
        if min(depth, sample_size, candidate_limit) < 1:
            raise ValueError("Expectimax settings must be positive.")
        self.depth = depth
        self.sample_size = sample_size
        self.candidate_limit = candidate_limit
        self._layouts: tuple[Layout, ...] = ()

    def __call__(self, shot_history: tuple[Shot, ...], rng: Random) -> Cell:
        self._layouts = tuple(compatible_layouts(self._layouts, shot_history))
        if not self._layouts:
            self._layouts = tuple(
                sample_layouts(
                    BOARD_SIZE, FLEET, shot_history, rng,
                    sample_size=self.sample_size,
                )
            )
        if not self._layouts:
            return choose_random_shot(shot_history, rng)

        tried = frozenset(cell for cell, _, _ in shot_history)
        ranked = rank_shots(
            self._layouts, tried,
            depth=self.depth,
            candidate_limit=self.candidate_limit,
        )
        if not ranked:
            raise ValueError("No shots remain against the compatible fleets.")
        return ranked[0][0]