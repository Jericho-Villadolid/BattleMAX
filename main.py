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

def parse_coordinate(text: str) -> tuple[int, int]:
    text = text.strip().upper()
    row = ord(text[0]) - ord("A") if text else -1
    col = text[1:]
    if not (0 <= row < BOARD_SIZE and col.isascii() and col.isdecimal()):
        raise ValueError("Enter a coordinate from A1 to J10.")
    if not 1 <= int(col) <= BOARD_SIZE:
        raise ValueError("Enter a coordinate from A1 to J10.")
    return row, int(col) - 1


def setup_player_board(rng: Random) -> Board:
    while True:
        mode = input("Place ships manually or randomly? [M/R] ").strip().upper()
        if mode == "R":
            return build_random_board(rng)
        if mode == "M":
            break
        print("Enter M or R.")

    board = Board()
    for length in FLEET:
        while True:
            entry = input(f"Place length-{length} ship (e.g. B4 H): ").upper().split()
            if len(entry) != 2:
                print("Enter a coordinate and a direction, such as B4 H.")
                continue
            try:
                start = parse_coordinate(entry[0])
            except ValueError as error:
                print(error)
                continue
            if board.place_ship(start, entry[1]):
                break
            print("Use H or V and keep the ship on the board without overlap.")
    return board

def play_player_turn(match: Match):
    player = 0
    while match.turn == player and match.winner is None:
        try:
            cell = parse_coordinate(input("Fire at a cell (e.g. B4): "))
            outcome, sunk_length = match.fire(player, cell)
        except ValueError as error:
            print(error)
            continue

        if outcome == "sunk":
            print(f"You sank a length-{sunk_length} ship!")
        elif outcome == "hit":
            print("Hit!")
        else:
            print("Miss.")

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

def main():
    placement_rng = Random(171)
    targeting_rng = Random(172)

    player_board = setup_player_board(placement_rng)
    computer_board = build_random_board(placement_rng)
    match = Match(player_board, computer_board)

    print("Fleets ready. You go first.")
    while match.winner is None:
        if match.turn == 0:
            play_player_turn(match)
        else:
            play_computer_turn(match, targeting_rng)

    print("You win!" if match.winner == 0 else "Computer wins!")


if __name__ == "__main__":
    main()