import unittest
from random import Random

from ai.density_policy import choose_density_shot
from game.placement import build_random_board


class DensityPolicyTests(unittest.TestCase):
    def test_first_shot_prefers_the_centre_over_a_corner(self):
        cell = choose_density_shot((), Random(1))

        self.assertIn(cell[0], range(3, 7))
        self.assertIn(cell[1], range(3, 7))

    def test_after_a_hit_it_shoots_next_to_it(self):
        history = (((4, 4), "hit", None),)

        row, col = choose_density_shot(history, Random(1))

        self.assertEqual(abs(row - 4) + abs(col - 4), 1)

    def test_sunk_ship_cells_stop_attracting_shots(self):
        history = (
            ((4, 4), "hit", None),
            ((4, 5), "sunk", 2),
            ((0, 0), "miss", None),
        )

        row, col = choose_density_shot(history, Random(1))

        self.assertGreater(abs(row - 4) + min(abs(col - 4), abs(col - 5)), 1)

    def test_plays_a_full_game_without_repeating_a_cell(self):
        board = build_random_board(Random(2))
        rng = Random(3)
        history = []
        while not board.defeated:
            cell = choose_density_shot(tuple(history), rng)
            outcome, length = board.receive_shot(cell)
            history.append((cell, outcome, length))

        self.assertEqual(len({cell for cell, _, _ in history}), len(history))
        self.assertLess(len(history), 80)
