from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
from random import Random
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ai.genetic_evolution import replay_shots
from ai.genetic_learning import (
    ANCHOR_SEEDS, LEARNING_REPLAYS, REPLAY_LIMIT, GeneticLearning, Replay, improve_strategy,
)
from ai.genetic_policy import Strategy, load_strategy
from game.engine import Match
from game.placement import build_random_board


def finish_match():
    player = build_random_board(Random(23))
    computer = build_random_board(Random(34))
    match = Match(player, computer)
    player_miss = min(
        (row, col) for row in range(10) for col in range(10)
        if (row, col) not in computer.occupied_cells
    )
    computer_miss = min(
        (row, col) for row in range(10) for col in range(10)
        if (row, col) not in player.occupied_cells
    )
    match.fire(0, player_miss)
    match.fire(1, min(player.occupied_cells))
    match.fire(1, computer_miss)
    for cell in sorted(computer.occupied_cells):
        match.fire(0, cell)
    return match, player


class GeneticLearningTests(unittest.TestCase):
    def test_uses_simulated_weights_until_a_completed_match_is_saved(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "learning.sqlite3"
            learner = GeneticLearning(path)
            self.assertEqual(learner.policy().strategy, load_strategy())
            self.assertFalse(path.exists())
            match = Match(build_random_board(Random(1)), build_random_board(Random(2)))
            with self.assertRaises(ValueError):
                learner.record_match(match)
            self.assertFalse(path.exists())

    def test_records_fleet_feedback_result_and_reloads_new_weights(self):
        match, player = finish_match()
        learned = Strategy(10, 2, 16, 18, 0)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "learning.sqlite3"
            learner = GeneticLearning(path)
            with patch("ai.genetic_learning.improve_strategy", return_value=learned) as update:
                learner.record_match(match)
            self.assertEqual(GeneticLearning(path).policy().strategy, learned)
            with closing(sqlite3.connect(path)) as database:
                fleet, shots, winner, weights = database.execute(
                    "SELECT fleet, shots, winner, weights FROM matches"
                ).fetchone()
            replay = Replay.from_storage(fleet, shots)
            self.assertEqual(replay.board().ships, player.ships)
            self.assertEqual(replay.shots, match.shot_history(1))
            self.assertEqual(winner, match.winner)
            self.assertEqual(json.loads(weights), asdict(learned))
            update.assert_called_once_with(load_strategy(), (replay,), 1)

    def test_concurrent_writers_each_save_and_train_on_the_latest_record(self):
        match, _ = finish_match()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "learning.sqlite3"
            with patch(
                "ai.genetic_learning.improve_strategy", side_effect=lambda incumbent, *_: incumbent
            ) as update, ThreadPoolExecutor(max_workers=2) as executor:
                calls = [executor.submit(GeneticLearning(path).record_match, match) for _ in range(2)]
                for call in calls:
                    call.result()
            self.assertEqual([len(call.args[1]) for call in update.call_args_list], [1, 2])
            with closing(sqlite3.connect(path)) as database:
                self.assertEqual(database.execute("SELECT COUNT(*) FROM matches").fetchone()[0], 2)

    def test_replay_storage_and_training_window_stay_bounded(self):
        match, _ = finish_match()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "learning.sqlite3"
            learner = GeneticLearning(path)
            with patch(
                "ai.genetic_learning.improve_strategy", side_effect=lambda incumbent, *_: incumbent
            ) as update:
                for _ in range(REPLAY_LIMIT + 1):
                    learner.record_match(match)
            self.assertEqual(len(update.call_args.args[1]), LEARNING_REPLAYS)
            with closing(sqlite3.connect(path)) as database:
                rows = database.execute("SELECT id FROM matches ORDER BY id").fetchall()
            self.assertEqual([row[0] for row in rows], list(range(2, REPLAY_LIMIT + 2)))

    def test_learning_promotes_a_candidate_only_if_it_improves_replay_and_anchor(self):
        match, _ = finish_match()
        replay = Replay.from_match(match)
        base = Strategy(0, 1, 0, 1, 0)
        learned = improve_strategy(base, (replay,), seed=1)

        def player_cost(strategy):
            return replay_shots(strategy, replay.board()) + replay_shots(
                strategy, replay.board(), replay.shots[:1]
            )

        def anchor_cost(strategy):
            return sum(
                replay_shots(strategy, build_random_board(Random(seed))) for seed in ANCHOR_SEEDS
            )

        self.assertNotEqual(learned, base)
        self.assertLess(player_cost(learned), player_cost(base))
        self.assertLessEqual(anchor_cost(learned), anchor_cost(base))
