from collections import Counter
from collections.abc import Iterable, Iterator

from game.board import ship_cells

Cell = tuple[int, int]
Placement = frozenset[Cell]
Layout = tuple[Placement, ...]
Feedback = tuple[str, int | None]
Shot = tuple[Cell, str, int | None]


def enumerate_layouts(
    board_size: int, fleet: tuple[int, ...]
) -> Iterator[Layout]:
    """Yield complete, non-overlapping fleets for a square board."""
    if board_size < 1 or any(length < 1 for length in fleet):
        raise ValueError("Board size and ship lengths must be positive.")

    lengths = tuple(sorted(fleet, reverse=True))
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