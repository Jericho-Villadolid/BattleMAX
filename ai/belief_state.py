from collections.abc import Iterator

from game.board import ship_cells

Cell = tuple[int, int]
Placement = frozenset[Cell]
Layout = tuple[Placement, ...]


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