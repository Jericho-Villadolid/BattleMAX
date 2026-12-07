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