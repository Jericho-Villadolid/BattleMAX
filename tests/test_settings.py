import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

try:
    import desktop
except ImportError:  # pygame is optional for the engine and AI tests
    desktop = None


@unittest.skipIf(desktop is None, "pygame-ce is not installed")
class SettingsFileTests(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "BattleMAX" / "settings.json"
            desktop.save_settings(path, {"music": 20, "sfx": 70}, True, "Fullscreen")

            volumes, reduced, mode = desktop.load_settings(path)

        self.assertEqual(volumes, {"music": 20, "sfx": 70})
        self.assertTrue(reduced)
        self.assertEqual(mode, "Fullscreen")

    def test_missing_corrupt_and_out_of_range_files_fall_back_safely(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            self.assertEqual(desktop.load_settings(path)[2], "Windowed")

            path.write_text("not json", encoding="utf-8")
            self.assertEqual(desktop.load_settings(path)[0], desktop.DEFAULT_VOLUMES)

            path.write_text(json.dumps({"music": 999, "sfx": -5, "display_mode": "Nope"}))
            volumes, reduced, mode = desktop.load_settings(path)

        self.assertEqual(volumes, {"music": 100, "sfx": 0})
        self.assertFalse(reduced)
        self.assertEqual(mode, "Windowed")
