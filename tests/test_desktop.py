from concurrent.futures import Future
import os
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from ai.density_policy import choose_density_shot

try:
    from desktop import DEFAULT_VOLUMES, load_settings, resolve_ai_shot, save_settings
    _HAS_PYGAME = True
except ImportError:
    _HAS_PYGAME = False


@unittest.skipUnless(_HAS_PYGAME, "pygame-ce is not installed")
class SettingsTests(unittest.TestCase):
    def test_settings_round_trip_and_replace(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "settings.json"
            volumes = {**DEFAULT_VOLUMES, "music": 18}
            save_settings(path, volumes, True, "Borderless")
            self.assertEqual(load_settings(path), (volumes, True, "Borderless"))
            save_settings(path, DEFAULT_VOLUMES, False, "Windowed")
            self.assertEqual(load_settings(path), (DEFAULT_VOLUMES, False, "Windowed"))
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_missing_corrupt_and_partially_valid_settings(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            self.assertEqual(load_settings(path), (DEFAULT_VOLUMES, False, "Windowed"))
            path.write_text("{", encoding="utf-8")
            self.assertEqual(load_settings(path), (DEFAULT_VOLUMES, False, "Windowed"))
            path.write_text(
                '{"music": 201, "sfx": false, "reduced_motion": 1, "display_mode": []}',
                encoding="utf-8",
            )
            self.assertEqual(
                load_settings(path), ({**DEFAULT_VOLUMES, "music": 100}, False, "Windowed")
            )


@unittest.skipUnless(_HAS_PYGAME, "pygame-ce is not installed")
class WorkerTests(unittest.TestCase):
    def test_worker_failure_logs_and_recovers_with_a_legal_shot(self):
        future = Future()
        future.set_exception(RuntimeError("test worker failure"))
        history = (((4, 4), "miss", None),)
        with self.assertLogs("desktop", level="ERROR") as logged:
            shot = resolve_ai_shot(future, history, Random(17))
        self.assertEqual(shot, choose_density_shot(history, Random(17)))
        self.assertIn("test worker failure", "\n".join(logged.output))