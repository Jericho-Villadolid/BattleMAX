from random import Random

from ai.random_policy import choose_random_shot
from game.engine import Match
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

def play_computer_turn(match: Match, rng: Random):
    computer = 1
    while match.turn == computer and match.winner is None:
        history = match.shot_history(computer)
        cell = choose_random_shot(history, rng)
        outcome, sunk_length = match.fire(computer, cell)
        row, col = cell
        coordinate = f"{chr(ord('A') + row)}{col + 1}"
        if outcome == "sunk":
            print(f"Computer fired at {coordinate} and sank a length-{sunk_length} ship.")
        else:
            print(f"Computer fired at {coordinate}: {outcome}.")