from collections import Counter, defaultdict
from collections.abc import Callable
from functools import lru_cache
from random import Random

from ai.belief_state import Cell, Feedback, Layout, Shot, sample_layouts
from ai.density_policy import placement_density
from ai.fleet_sample import FleetSample
from config import BOARD_SIZE, FLEET


BRANCH_REFILL_TARGET = 8
BRANCH_NODE_BUDGET = 512
BranchSampler = Callable[[tuple[Shot, ...], int], list[Layout]]


def rank_shots(
    layouts: tuple[Layout, ...],
    tried: frozenset[Cell],
    *,
    depth: int = 2,
    candidate_limit: int = 6,
    branch_sample_size: int = 0,
    branch_sampler: BranchSampler | None = None,
) -> list[tuple[Cell, float]]:
    """Return shortlisted shots in ascending order of expected total cost."""
    if not layouts:
        raise ValueError("At least one compatible fleet layout is required.")
    if depth < 1 or candidate_limit < 1:
        raise ValueError("Depth and candidate limit must be positive.")

    if branch_sample_size < 0 or (branch_sample_size and branch_sampler is None):
        raise ValueError("Branch sampling requires a nonnegative size and a sampler.")

    # A refill can introduce cells that were absent from the root sample.
    available = {cell for layout in layouts for ship in layout for cell in ship}
    if branch_sample_size:
        available.update((row, col) for row in range(BOARD_SIZE) for col in range(BOARD_SIZE))
    cells = sorted(available - tried)
    flags = {cell: 1 << index for index, cell in enumerate(cells)}
    ships: list[tuple[tuple[int, int], ...]] = []
    fleets: list[int] = []
    ids: dict[frozenset[frozenset[Cell]], int] = {}

    def encode(layout: Layout) -> int:
        key = frozenset(layout)
        if key not in ids:
            ids[key] = len(ships)
            masks = tuple((sum(flags[cell] for cell in ship - tried), len(ship)) for ship in layout)
            ships.append(masks)
            fleets.append(sum(mask for mask, _ in masks))
        return ids[key]

    def refill(group: tuple[int, ...], hypothetical: tuple[Shot, ...]) -> tuple[int, ...]:
        distinct = set(group)
        if branch_sampler is None or len(distinct) >= max(1, branch_sample_size // 2):
            return group
        draws = branch_sampler(hypothetical, branch_sample_size - len(distinct))
        additional = []
        for layout in draws:
            index = encode(layout)
            if index not in distinct:
                additional.append(index)
                distinct.add(index)
        return (*group, *additional)

    def ranked_flags(group: tuple[int, ...], fired: int) -> list[int]:
        counts: Counter[int] = Counter()
        for index in group:
            remaining = fleets[index] & ~fired
            while remaining:
                flag = remaining & -remaining
                counts[flag] += 1
                remaining ^= flag
        return sorted(counts, key=lambda flag: (-counts[flag], flag))

    def shot_cost(
        flag: int, group: tuple[int, ...], fired: int, steps: int,
        hypothetical: tuple[Shot, ...] = (),
    ) -> float:
        branches: dict[Feedback, list[int]] = defaultdict(list)
        for index in group:
            feedback: Feedback = ("miss", None)
            for mask, length in ships[index]:
                if mask & flag:
                    feedback = ("sunk", length) if mask & ~fired == flag else ("hit", None)
                    break
            branches[feedback].append(index)
        next_fired = fired | flag
        continuation = 0.0
        for feedback, branch in branches.items():
            # Keep probabilities tied to the parent draws. Additional draws
            # estimate continuation cost conditional on this outcome.
            weight = len(branch) / len(group)
            child = tuple(branch)
            if branch_sample_size and steps >= 0 and fleets[branch[0]] & ~next_fired:
                next_history = (*hypothetical, (cells[flag.bit_length() - 1], *feedback))
                enriched = refill(child, next_history)
            else:
                next_history = ()
                enriched = child
            continuation += weight * remaining_cost(enriched, next_fired, steps, next_history)
        return 1.0 + continuation

    @lru_cache(maxsize=None)
    def remaining_cost(
        group: tuple[int, ...], fired: int, steps: int, hypothetical: tuple[Shot, ...],
    ) -> float:
        first = fleets[group[0]] & ~fired
        if all(fleets[index] & ~fired == first for index in group):
            return float(first.bit_count())

        ranked = ranked_flags(group, fired)
        if steps <= 0:
            # Greedy rollouts use the replenished leaf posterior as-is.
            return shot_cost(ranked[0], group, fired, -1)
        return min(
            shot_cost(flag, group, fired, steps - 1, hypothetical)
            for flag in ranked[:candidate_limit]
        )

    group = tuple(encode(layout) for layout in layouts)
    scored = [
        (cells[flag.bit_length() - 1], shot_cost(flag, group, 0, depth - 1))
        for flag in ranked_flags(group, 0)[:candidate_limit]
    ]
    remaining_cost.cache_clear()
    return sorted(scored, key=lambda shot: (shot[1], shot[0]))


class ExpectimaxPolicy(FleetSample):
    def __init__(
        self,
        *,
        depth: int = 2,
        sample_size: int = 32,
        candidate_limit: int = 6,
        branch_sample_size: int = 0,
    ) -> None:
        if min(depth, sample_size, candidate_limit) < 1:
            raise ValueError("Expectimax settings must be positive.")
        if branch_sample_size < 0:
            raise ValueError("Branch sample size must be nonnegative.")
        super().__init__(sample_size)
        self.depth = depth
        self.candidate_limit = candidate_limit
        self.branch_sample_size = branch_sample_size

    def __call__(self, shot_history: tuple[Shot, ...], rng: Random) -> Cell:
        self.update_sample(shot_history, rng, sample_layouts)
        if not self._layouts:
            return self.fallback_shot(shot_history, rng)

        tried = frozenset(cell for cell, _, _ in shot_history)
        density = placement_density(shot_history)
        if density:
            best_density = min(density, key=lambda cell: (-density[cell], cell))
            # A strong placement-density target can be missing from a finite
            # sample. Let the independent model supply that shot.
            if not any(best_density in ship for layout in self._layouts for ship in layout):
                return best_density

        def sample_branch(hypothetical: tuple[Shot, ...], count: int) -> list[Layout]:
            return sample_layouts(
                BOARD_SIZE, FLEET, (*shot_history, *hypothetical), branch_rng,
                sample_size=count, node_budget=BRANCH_NODE_BUDGET,
            )

        branch_rng = Random(0)
        branch_rng.setstate(rng.getstate())
        ranked = rank_shots(
            self._layouts, tried,
            depth=self.depth,
            candidate_limit=self.candidate_limit,
            branch_sample_size=self.branch_sample_size,
            branch_sampler=sample_branch,
        )
        if not ranked:
            return self.fallback_shot(shot_history, rng)
        return ranked[0][0]
