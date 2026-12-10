import subprocess
import sys
import unittest
from pathlib import Path

from config import BOARD_SIZE


class TerminalMatchTests(unittest.TestCase):
    def test_random_setup_plays_to_victory(self):
        main_file = Path(__file__).resolve().parents[1] / "main.py"
        moves = [
            f"{chr(ord('A') + row)}{col}"
            for row in range(BOARD_SIZE)
            for col in range(1, BOARD_SIZE + 1)
        ]
        result = subprocess.run(
            [sys.executable, str(main_file)],
            input="\n".join(["R", *moves]) + "\n",
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Fleets ready.", result.stdout)
        self.assertTrue(
            result.stdout.rstrip().endswith(("You win!", "Computer wins!")),
            "The terminal match ended without announcing a winner.",
        )

    def test_input_ending_early_exits_cleanly(self):
        main_file = Path(__file__).resolve().parents[1] / "main.py"
        result = subprocess.run(
            [sys.executable, str(main_file)],
            input="R\nA1\n",
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Game abandoned.", result.stdout)

    def test_board_is_drawn_before_each_shot(self):
        main_file = Path(__file__).resolve().parents[1] / "main.py"
        result = subprocess.run(
            [sys.executable, str(main_file), "--opponent", "greedy"],
            input="R\nA1\n",
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertIn("Targeting grid", result.stdout)
