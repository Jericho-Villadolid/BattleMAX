from random import Random

from config import BOARD_SIZE


def choose_random_shot(shot_history, rng: Random):
    tried = {cell for cell, outcome, sunk_length in shot_history}

    available = [
        (row, col)
        for row in range(BOARD_SIZE)
        for col in range(BOARD_SIZE)
        if (row, col) not in tried
    ]

    if not available:
        raise ValueError("No untried cells remain.")

    return rng.choice(available)