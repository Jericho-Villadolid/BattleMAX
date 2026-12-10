import argparse
import argparse
from random import Random

from ai.expectimax_policy import ExpectimaxPolicy
from ai.genetic_persistence import GeneticStateStore
from ai.greedy_policy import GreedyPolicy
from ai.random_policy import choose_random_shot
from config import BOARD_SIZE, FLEET
from game.board import Board
from game.engine import Match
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


def make_policy(name: str, *, genetic_store: GeneticStateStore | None = None):
    if name == "expectimax":
        return ExpectimaxPolicy()
    if name == "greedy":
        return GreedyPolicy()
    if name == "genetic":
        store = genetic_store if genetic_store is not None else GeneticStateStore()
        return store.make_policy()
    return choose_random_shot


def render_boards(player_board: Board, player_shots, computer_shots) -> str:
    """Draw your fleet (with incoming fire) beside your targeting grid."""
    incoming = {cell: outcome for cell, outcome, _ in computer_shots}
    outgoing = {cell: outcome for cell, outcome, _ in player_shots}
    header = "   " + " ".join(str(n) for n in range(1, BOARD_SIZE + 1))
    width = len(header)
    lines = [f"{'Your fleet':<{width}}    Targeting grid", f"{header}    {header}"]
    for row in range(BOARD_SIZE):
        left, right = [], []
        for col in range(BOARD_SIZE):
            cell = (row, col)
            if cell in incoming:
                left.append("X" if incoming[cell] != "miss" else "o")
            else:
                left.append("#" if cell in player_board.occupied_cells else ".")
            if cell in outgoing:
                right.append("X" if outgoing[cell] != "miss" else "o")
            else:
                right.append(".")
        label = f"{chr(ord('A') + row):<2} "
        lines.append(f"{label}{' '.join(left)}    {label}{' '.join(right)}")
    lines.append("# ship   X hit   o miss   . untried")
    return "\n".join(lines)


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


def play_player_turn(match: Match, player_board: Board):
    player = 0
    while match.turn == player and match.winner is None:
        print(render_boards(player_board, match.shot_history(0), match.shot_history(1)))
        print(render_boards(player_board, match.shot_history(0), match.shot_history(1)))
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


def play_computer_turn(match: Match, rng: Random, policy=choose_random_shot):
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


def main(argv=None):
    parser = argparse.ArgumentParser(description="Terminal BattleMAX.")
    parser.add_argument(
        "--opponent",
        choices=("random", "greedy", "expectimax", "genetic"),
        default="random",
    )
    args = parser.parse_args(argv)

    placement_rng = Random(171)
    targeting_rng = Random(172)
    genetic_store = GeneticStateStore() if args.opponent == "genetic" else None
    policy = make_policy(args.opponent, genetic_store=genetic_store)

    try:
        player_board = setup_player_board(placement_rng)
        computer_board = build_random_board(placement_rng)
        match = Match(player_board, computer_board)

        computer_board = build_random_board(placement_rng)
        match = Match(player_board, computer_board)

        print("Fleets ready. You go first.")
        while match.winner is None:
            if match.turn == 0:
                play_player_turn(match, player_board)
            else:
                play_computer_turn(match, targeting_rng, policy)
    except (EOFError, KeyboardInterrupt):
        print("\nGame abandoned.")
        print("\nGame abandoned.")
        return

    print(render_boards(player_board, match.shot_history(0), match.shot_history(1)))
    print(render_boards(player_board, match.shot_history(0), match.shot_history(1)))
    print("You win!" if match.winner == 0 else "Computer wins!")


if __name__ == "__main__":
    main()
