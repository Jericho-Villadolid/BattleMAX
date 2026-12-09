import unittest

from game.board import Board, ship_cells


class BoardPlacementTests(unittest.TestCase):
    def test_rejected_placement_preserves_fleet_and_allows_retry(self):
        board = Board()
        self.assertTrue(board.place_ship((0, 0), "H"))
        occupied_before = board.occupied_cells.copy()
        cases = [
            ("overlap", (0, 2), "V"),
            ("past right edge", (1, 7), "H"),
            ("past bottom edge", (7, 0), "V"),
        ]
        for reason, start, direction in cases:
            with self.subTest(reason=reason):
                self.assertFalse(board.place_ship(start, direction))
                self.assertEqual(len(board.ships), 1)
                self.assertEqual(board.occupied_cells, occupied_before)
        self.assertTrue(board.place_ship((1, 0), "H"))
        self.assertEqual(len(board.ships[1]), 4)
        self.assertEqual(len(board.occupied_cells), 9)

    def test_ship_cells_rejects_unknown_direction(self):
        with self.assertRaises(ValueError):
            ship_cells((0, 0), 2, "D")
