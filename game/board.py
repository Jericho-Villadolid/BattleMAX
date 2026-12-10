from config import BOARD_SIZE, FLEET

def ship_cells (start, length, direction):
    if direction not in ("H", "V"):
        raise ValueError("Direction must be 'H' or 'V'.")
    row, col = start
    cells = []
    for offset in range(length):
        if direction == "H":
            cells.append((row, col + offset))
        else:
            cells.append((row + offset, col))
    return cells

def fits_on_board (cells):
    for row, col in cells:
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            return False
    return True

def can_place_ship (start, length, direction, occupied_cells):
    if direction not in ("H", "V") or length <= 0:
        return False
    cells = ship_cells(start, length, direction)
    return fits_on_board(cells) and occupied_cells.isdisjoint(cells)

class Board:
    def __init__(self):
        self.placements = {}
        self.occupied_cells = set()
        self.shots_received = set()
        self.locked = False

    def lock(self):
        """Freeze the fleet. A match locks both boards so ships cannot move."""
        self.locked = True

    @property
    def ships(self):
        return [self.placements[index] for index in sorted(self.placements)]

    def next_unplaced_ship(self, after=None):
        start = 0 if after is None else after + 1
        for offset in range(len(FLEET)):
            index = (start + offset) % len(FLEET)
            if index not in self.placements:
                return index
        return None

    def place_ship(self, start, direction, ship_index=None):
        if self.locked or self.shots_received:
            return False
        if ship_index is None:
            ship_index = self.next_unplaced_ship()
        if (
            ship_index is None
            or not 0 <= ship_index < len(FLEET)
            or ship_index in self.placements
        ):
            return False
        length = FLEET[ship_index]
        if not can_place_ship(start, length, direction, self.occupied_cells):
            return False
        cells = ship_cells(start, length, direction)
        self.placements[ship_index] = cells
        self.occupied_cells.update(cells)
        return True

    def retrieve_ship(self, ship_index):
        if self.locked or self.shots_received:
            return None
        cells = self.placements.pop(ship_index, None)
        if cells is not None:
            self.occupied_cells.difference_update(cells)
        return cells

    def receive_shot(self, cell):
        if not fits_on_board([cell]):
            raise ValueError("Shot is outside the board.")
        if cell in self.shots_received:
            raise ValueError("That cell has already been targeted.")
        self.shots_received.add(cell)
        for ship in self.ships:
            if cell in ship:
                if self.shots_received.issuperset(ship):
                    return "sunk", len(ship)
                return "hit", None
        return "miss", None

    @property
    def fleet_ready(self):
        return len(self.placements) == len(FLEET)

    @property
    def defeated(self):
        return self.fleet_ready and self.shots_received.issuperset(
            self.occupied_cells
        )

