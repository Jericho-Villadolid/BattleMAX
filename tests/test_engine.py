import unittest

from config import FLEET
from game.board import Board
from game.engine import Match


def ready_board():
    board = Board()
    for row in range(len(FLEET)):
        board.place_ship((row, 0), "H")
    return board


class MatchTests(unittest.TestCase):
    def setUp(self):
        self.match = Match(ready_board(), ready_board())
    def test_hit_and_sink_keep_turn_then_miss_passes_it(self):
        match = self.match
        self.assertEqual(match.fire(0, (4, 0)), ("hit", None))
        self.assertEqual(match.turn, 0)
        self.assertEqual(match.fire(0, (4, 1)), ("sunk", 2))
        self.assertEqual(match.turn, 0)
        self.assertIsNone(match.winner)
        self.assertEqual(match.fire(0, (9, 9)), ("miss", None))
        self.assertEqual(match.turn, 1)
        self.assertEqual(match.shot_history(0), (
            ((4, 0), "hit", None),
            ((4, 1), "sunk", 2),
            ((9, 9), "miss", None),
        ))
        self.assertEqual(match.shot_history(1), ())

    def test_final_sink_ends_match(self):
        match = self.match
        for row, length in enumerate(FLEET):
            for col in range(length):
                self.assertIsNone(match.winner)
                outcome = match.fire(0, (row, col))

        self.assertEqual(outcome, ("sunk", FLEET[-1]))
        self.assertEqual(match.winner, 0)
        with self.assertRaises(ValueError):
            match.fire(0, (9, 9))

    def test_rejected_shots_preserve_match_state(self):
        match = self.match
        match.fire(0, (0, 0))
        history = match.shot_history(0)
        cases = [
            ("repeated shot", 0, (0, 0)),
            ("outside board", 0, (-1, 0)),
            ("wrong player", 1, (9, 9)),
        ]
        for reason, player, cell in cases:
            with self.subTest(reason=reason):
                with self.assertRaises(ValueError):
                    match.fire(player, cell)
                self.assertEqual(match.turn, 0)
                self.assertEqual(match.shot_history(0), history)
                self.assertEqual(match.shot_history(1), ())
                self.assertIsNone(match.winner)
        self.assertEqual(match.fire(0, (0, 1)), ("hit", None))

    def test_match_retains_its_fleet_when_setup_board_is_edited(self):
        first, second = ready_board(), ready_board()
        match = Match(first, second)
        self.assertIsNotNone(second.retrieve_ship(0))
        for row, length in enumerate(FLEET):
            for col in range(length):
                match.fire(0, (row, col))
        self.assertEqual(match.winner, 0)
        self.assertEqual(second.shots_received, set())
