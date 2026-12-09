from collections import Counter
from collections.abc import Iterable, Iterator
from functools import lru_cache
from random import Random

from game.board import ship_cells

Cell = tuple[int, int]
Placement = frozenset[Cell]
Layout = tuple[Placement, ...]
Feedback = tuple[str, int | None]
Shot = tuple[Cell, str, int | None]

@lru_cache(maxsize=32)
def _placements_by_length(
    board_size: int, lengths: tuple[int, ...]
) -> dict[int, tuple[Placement, ...]]:
    placements: dict[int, tuple[Placement, ...]] = {}

    for length in dict.fromkeys(lengths):
        options = []
        directions = ("H",) if length == 1 else ("H", "V")

        for row in range(board_size):
            for col in range(board_size):
                for direction in directions:
                    cells = ship_cells((row, col), length, direction)
                    if all(r < board_size and c < board_size for r, c in cells):
                        options.append(frozenset(cells))

        placements[length] = tuple(options)

    return placements


def enumerate_layouts(
    board_size: int, fleet: tuple[int, ...]
) -> Iterator[Layout]:
    """Yield complete, non-overlapping fleets for a square board."""
    if board_size < 1 or any(length < 1 for length in fleet):
        raise ValueError("Board size and ship lengths must be positive.")

    lengths = tuple(sorted(fleet, reverse=True))
    placements = _placements_by_length(board_size, lengths)

    def extend(
        layout: Layout, occupied: frozenset[Cell], previous_index: int
    ) -> Iterator[Layout]:
        depth = len(layout)
        if depth == len(lengths):
            yield layout
            return

        length = lengths[depth]
        first_index = 0
        if depth > 0 and length == lengths[depth - 1]:
            first_index = previous_index + 1

        options = placements[length]
        for index in range(first_index, len(options)):
            candidate = options[index]
            if occupied.isdisjoint(candidate):
                yield from extend(
                    (*layout, candidate), occupied | candidate, index
                )

    yield from extend((), frozenset(), -1)


def predict_feedback(
    layout: Layout, cell: Cell, previously_shot: set[Cell]
) -> Feedback:
    """Return the feedback for firing at an untried cell."""
    for ship in layout:
        if cell in ship:
            if ship.difference(previously_shot) == {cell}:
                return "sunk", len(ship)
            return "hit", None

    return "miss", None


def compatible_layouts(
    layouts: Iterable[Layout], shot_history: Iterable[Shot]
) -> Iterator[Layout]:
    """Yield layouts that reproduce all observed feedback in order."""
    history = tuple(shot_history)

    for layout in layouts:
        previously_shot: set[Cell] = set()
        for cell, outcome, sunk_length in history:
            if predict_feedback(layout, cell, previously_shot) != (
                outcome,
                sunk_length,
            ):
                break

            previously_shot.add(cell)
        else:
            yield layout


def outcome_probabilities(
    board_size: int,
    layouts: Iterable[Layout],
    shot_history: Iterable[Shot],
) -> dict[Cell, dict[Feedback, float]]:
    """Score untried cells using equally weighted compatible layouts."""
    candidates = tuple(layouts)
    if not candidates:
        raise ValueError("At least one compatible fleet layout is required.")

    tried = {cell for cell, _, _ in shot_history}
    probabilities: dict[Cell, dict[Feedback, float]] = {}

    for row in range(board_size):
        for col in range(board_size):
            cell = (row, col)
            if cell in tried:
                continue

            counts = Counter(
                predict_feedback(layout, cell, tried) for layout in candidates
            )
            probabilities[cell] = {
                feedback: count / len(candidates)
                for feedback, count in counts.items()
            }

    return probabilities


@lru_cache(maxsize=128)
def placement_options(
    board_size: int, fleet: tuple[int, ...], history: tuple[Shot, ...]
) -> dict[int, tuple[Placement, ...]]:
    """Find individual placements consistent with the feedback they intersect."""
    if not history:
        return _placements_by_length(board_size, fleet)

    cell, outcome, sunk_length = history[-1]
    tried = {shot_cell for shot_cell, _, _ in history}
    previous = placement_options(board_size, fleet, history[:-1])

    def matches(option: Placement) -> bool:
        if cell not in option:
            return True
        if outcome == "miss":
            return False
        if option <= tried:
            return (outcome, sunk_length) == ("sunk", len(option))
        return (outcome, sunk_length) == ("hit", None)

    return {
        length: tuple(option for option in options if matches(option))
        for length, options in previous.items()
    }


def sample_layouts(
    board_size: int,
    fleet: tuple[int, ...],
    shot_history: Iterable[Shot],
    rng: Random,
    *,
    sample_size: int = 128,
    node_budget: int = 25_000,
) -> list[Layout]:
    """Restart after each fleet, with a shared budget of placement checks."""
    if board_size < 1 or any(length < 1 for length in fleet):
        raise ValueError("Board size and ship lengths must be positive.")
    if sample_size < 1 or node_budget < 1:
        raise ValueError("Sample size and node budget must be positive.")

    def bit(cell: Cell) -> int:
        row, col = cell
        return 1 << (row * board_size + col)

    history = tuple(shot_history)
    hits = {
        cell for cell, outcome, _ in history if outcome != "miss"
    }
    if any(not (0 <= row < board_size and 0 <= col < board_size) for row, col in hits):
        return []
    required = sum(bit(cell) for cell in hits)
    options = {
        length: tuple((sum(map(bit, ship)), ship) for ship in ships)
        for length, ships in placement_options(board_size, fleet, history).items()
    }
    by_hit = {
        bit(cell): [
            (length, mask, ship)
            for length, placements in options.items()
            for mask, ship in placements if mask & bit(cell)
        ]
        for cell in sorted(hits)
    }
    # Cover the most constrained hit first. Prefer options that explain more hits.
    hit_order = sorted(by_hit, key=lambda flag: len(by_hit[flag]))

    def random_candidates(length: int) -> Iterator[tuple[int, int, Placement]]:
        placements = options[length]
        if placements:
            first = rng.randrange(len(placements))
            yield length, *placements[first]
            indices = [index for index in range(len(placements)) if index != first]
            rng.shuffle(indices)
            for index in indices:
                yield length, *placements[index]

    def search(remaining: tuple[int, ...], occupied: int, uncovered: int) -> Layout | None:
        nonlocal node_budget
        if not remaining:
            return () if not uncovered else None
        if uncovered.bit_count() > sum(remaining) or not node_budget:
            return None

        if uncovered:
            flag = next(flag for flag in hit_order if flag & uncovered)
            candidates = by_hit[flag].copy()
            rng.shuffle(candidates)
            candidates.sort(key=lambda entry: -(entry[1] & uncovered).bit_count())
        else:
            candidates = random_candidates(remaining[0])

        for length, mask, ship in candidates:
            if not node_budget:
                break
            node_budget -= 1
            if mask & occupied or length not in remaining:
                continue
            index = remaining.index(length)
            rest = remaining[:index] + remaining[index + 1:]
            tail = search(rest, occupied | mask, uncovered & ~mask)
            if tail is not None:
                return (ship, *tail)
        return None

    samples = []
    lengths = list(fleet)
    for _ in range(sample_size):
        rng.shuffle(lengths)
        layout = search(tuple(lengths), 0, required)
        if layout is None:
            break
        samples.append(tuple(sorted(layout, key=lambda ship: (-len(ship), min(ship)))))
    return samples
