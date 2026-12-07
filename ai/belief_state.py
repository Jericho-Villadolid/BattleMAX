from collections import Counter
from collections.abc import Iterable, Iterator
from random import Random

from game.board import ship_cells

Cell = tuple[int, int]
Placement = frozenset[Cell]
Layout = tuple[Placement, ...]
Feedback = tuple[str, int | None]
Shot = tuple[Cell, str, int | None]

def _placements_by_length(
    board_size: int, lengths: tuple[int, ...]
) -> dict[int, list[Placement]]:
    placements: dict[int, list[Placement]] = {}

    for length in dict.fromkeys(lengths):
        options = []
        directions = ("H",) if length == 1 else ("H", "V")

        for row in range(board_size):
            for col in range(board_size):
                for direction in directions:
                    cells = ship_cells((row, col), length, direction)
                    if all(r < board_size and c < board_size for r, c in cells):
                        options.append(frozenset(cells))

        placements[length] = options

    return placements


def enumerate_layouts(
    board_size: int, fleet: tuple[int, ...]
) -> Iterator[Layout]:
    """Yield complete, non-overlapping fleets for a square board."""
    if board_size < 1 or any(length < 1 for length in fleet):
        raise ValueError("Board size and ship lengths must be positive.")

    lengths = tuple(sorted(fleet, reverse=True))
    placements = _placements_by_length(board_size, lengths)

    for length in dict.fromkeys(lengths):
        options = []
        directions = ("H",) if length == 1 else ("H", "V")

        for row in range(board_size):
            for col in range(board_size):
                for direction in directions:
                    cells = ship_cells((row, col), length, direction)
                    if all(r < board_size and c < board_size for r, c in cells):
                        options.append(frozenset(cells))

        placements[length] = options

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


def _placement_matches_history(placement: Placement, history: tuple[Shot, ...]) -> bool:
    tried_on_ship: set[Cell] = set()

    for cell, outcome, sunk_length in history:
        if cell not in placement:
            continue

        expected = predict_feedback((placement,), cell, tried_on_ship)
        if expected != (outcome, sunk_length):
            return False

        tried_on_ship.add(cell)

    return True


def sample_layouts(
    board_size: int,
    fleet: tuple[int, ...],
    shot_history: Iterable[Shot],
    rng: Random,
    *,
    sample_size: int = 128,
    node_budget: int = 25_000,
) -> list[Layout]:
    """Collect compatible fleets using bounded randomized backtracking."""
    if board_size < 1 or any(length < 1 for length in fleet):
        raise ValueError("Board size and ship lengths must be positive.")
    if sample_size < 1 or node_budget < 1:
        raise ValueError("Sample size and node budget must be positive.")

    history = tuple(shot_history)
    required_cells = {cell for cell, outcome, _ in history if outcome != "miss"}
    lengths = tuple(sorted(fleet, reverse=True))
    placements = _placements_by_length(board_size, lengths)

    for length, options in placements.items():
        compatible = [
            option for option in options
            if _placement_matches_history(option, history)
        ]
        rng.shuffle(compatible)
        placements[length] = compatible

    # At each depth, track which observed hits the remaining ships could cover.
    possible_cells: list[set[Cell]] = [set() for _ in range(len(lengths) + 1)]
    for depth in range(len(lengths) - 1, -1, -1):
        possible_cells[depth] = possible_cells[depth + 1].union(
            *placements[lengths[depth]]
        )

    samples: list[Layout] = []

    def search(layout: Layout, occupied: frozenset[Cell], previous_index: int) -> None:
        nonlocal node_budget
        depth = len(layout)

        if not (required_cells - occupied) <= possible_cells[depth]:
            return
        if depth == len(lengths):
            samples.append(layout)
            return

        length = lengths[depth]
        first_index = 0
        if depth > 0 and length == lengths[depth - 1]:
            first_index = previous_index + 1

        options = placements[length]
        for index in range(first_index, len(options)):
            if node_budget == 0 or len(samples) == sample_size:
                return

            node_budget -= 1
            candidate = options[index]
            if occupied.isdisjoint(candidate):
                search((*layout, candidate), occupied | candidate, index)

    search((), frozenset(), -1)
    return samples