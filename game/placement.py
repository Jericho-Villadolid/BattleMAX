from random import Random

from config import BOARD_SIZE, FLEET
from game.board import Board, can_place_ship

def build_random_board(rng: Random) -> Board:
    board = Board()
    for length in FLEET:
        placements = []
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                start = (row, col)
                for direction in ("H", "V"):
                    if can_place_ship(start, length, direction, board.occupied_cells):
                        placements.append((start, direction))
        if not placements:
            raise ValueError(f"No legal placement for a length-{length} ship.")
        start, direction = rng.choice(placements)
        board.place_ship(start, direction)
    return board