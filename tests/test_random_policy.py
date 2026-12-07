import unittest
from random import Random

from ai.random_policy import choose_random_shot
from config import BOARD_SIZE


class RandomPolicyTests(unittest.TestCase):
    def test_selects_the_only_untried_cell(self):
        remaining = (0, BOARD_SIZE - 1)
        history = [
            ((row, col), "miss", None)
            for row in range(BOARD_SIZE)
            for col in range(BOARD_SIZE)
            if (row, col) != remaining
        ]
        self.assertEqual(choose_random_shot(history, Random(171)), remaining)

    def test_same_seed_reproduces_shot_sequence(self):
        def play_opening(seed):
            rng = Random(seed)
            history = []
            for _ in range(5):
                cell = choose_random_shot(history, rng)
                history.append((cell, "miss", None))
            return [cell for cell, _, _ in history]
        opening = play_opening(171)
        self.assertEqual(opening, play_opening(171))
        self.assertEqual(len(set(opening)), 5)