from argparse import ArgumentParser
from random import Random

from ai.density_policy import choose_density_shot
from ai.expectimax_policy import ExpectimaxPolicy
from ai.greedy_policy import GreedyPolicy
from ai.genetic_learning import GeneticLearning
from ai.opponents import OPPONENT_LABELS
from ai.random_policy import choose_random_shot
from game.engine import Match
from config import BOARD_SIZE, FLEET
from game.board import Board
from game.placement import build_random_board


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
        draw_board("Your fleet", fleet=board.occupied_cells)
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

def draw_board(title, history=(), fleet=()):
    markers = {cell: "#" for cell in fleet}
    symbols = {"miss": "o", "hit": "X", "sunk": "S"}
    markers.update({cell: symbols[outcome] for cell, outcome, _ in history})
    print(f"\n{title}")
    print("  " + "".join(f"{col:>3}" for col in range(1, BOARD_SIZE + 1)))
    for row in range(BOARD_SIZE):
        print(chr(ord("A") + row) + " " + "".join(
            f"{markers.get((row, col), '.'):>3}" for col in range(BOARD_SIZE)
        ))


def play_player_turn(match: Match, player_board: Board):
    player = 0
    while match.turn == player and match.winner is None:
        draw_board("Your fleet", match.shot_history(1), player_board.occupied_cells)
        draw_board("Your targets", match.shot_history(0))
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

def play_computer_turn(match: Match, rng: Random, policy):
    computer = 1
    while match.turn == computer and match.winner is None:
        history = match.shot_history(computer)
        cell = policy(history, rng)
        outcome, sunk_length = match.fire(computer, cell)
        row, col = cell
        coordinate = f"{chr(ord('A') + row)}{col + 1}"
        if outcome == "sunk":
            print(f"Computer fired at {coordinate} and sank a length-{sunk_length} ship.")
        else:
            print(f"Computer fired at {coordinate}: {outcome}.")

def main():
    parser = ArgumentParser(description="Play BattleMAX in the terminal.")
    parser.add_argument(
        "--opponent", choices=(*OPPONENT_LABELS, "density"), default="random"
    )
    parser.add_argument("--branch-sample-size", type=int, default=0)
    args = parser.parse_args()
    if args.branch_sample_size < 0:
        parser.error("--branch-sample-size must be nonnegative.")
    learning = None
    if args.opponent == "genetic":
        learning = GeneticLearning()
        policy = learning.policy()
    elif args.opponent == "greedy":
        policy = GreedyPolicy(sample_size=32)
    elif args.opponent == "expectimax":
        policy = ExpectimaxPolicy(branch_sample_size=args.branch_sample_size)
    elif args.opponent == "density":
        policy = choose_density_shot
    else:
        policy = choose_random_shot

    placement_rng = Random(171)
    targeting_rng = Random(172)

    try:
        player_board = setup_player_board(placement_rng)
        match = Match(player_board, build_random_board(placement_rng))
        print("Fleets ready. You go first.")
        print("# ship, o miss, X hit, S sinking shot, . untried")
        while match.winner is None:
            if match.turn == 0:
                play_player_turn(match, player_board)
            else:
                play_computer_turn(match, targeting_rng, policy)
    except (EOFError, KeyboardInterrupt):
        print("\nMatch ended.")
        return

    print("You win!" if match.winner == 0 else "Computer wins!")
    if learning is not None:
        learning.record_match(match)


if __name__ == "__main__":
    main()
