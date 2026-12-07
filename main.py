from random import Random

from ai.random_policy import choose_random_shot
from game.engine import Match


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