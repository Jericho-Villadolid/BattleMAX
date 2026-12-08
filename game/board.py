from config import BOARD_SIZE, FLEET

def ship_cells (start, length, direction):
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
        self.ships = []
        self.occupied_cells = set()
        self.shots_received = set()
    def place_ship(self, start, direction):
        if len(self.ships) >= len(FLEET):
            return False
        length = FLEET[len(self.ships)]
        if not can_place_ship(start, length, direction, self.occupied_cells):
            return False
        cells = ship_cells(start, length, direction)
        self.ships.append(cells)
        self.occupied_cells.update(cells)
        return True

    def undo_placement(self):
        if not self.ships or self.shots_received:
            return None
        cells = self.ships.pop()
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
        return len(self.ships) == len(FLEET)

    @property
    def defeated(self):
        return self.fleet_ready and self.shots_received.issuperset(
            self.occupied_cells
        )

