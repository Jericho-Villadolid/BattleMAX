from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter
import unittest

from ai.features import (
    DEFAULT_HUMAN_PRIOR,
    FEATURE_NAMES,
    NUM_FEATURES,
    compute_cell_features,
    heatmap_to_human_prior,
    is_target_mode,
    smooth_human_prior,
)
from ai.genetic_policy import (
    CHROMOSOME_LENGTH,
    FALLBACK_CHAMPION,
    Chromosome,
    GeneticPolicy,
    load_default_champion,
)
from benchmark import benchmark, run_policy
from config import BOARD_SIZE, FLEET
from evaluate_benchmark import make_summary, paired_shot_differences
from game.placement import build_random_board


class FeatureExtractionTests(unittest.TestCase):
    def test_hunt_vs_target_mode_and_sunk_ship_resolution(self):
        self.assertFalse(is_target_mode(()))
        self.assertFalse(is_target_mode((((0, 0), "miss", None),)))

        # Unresolved hit switches to target mode
        open_hit_history = (((2, 2), "hit", None),)
        self.assertTrue(is_target_mode(open_hit_history))

        # Sunk length-2 ship resolves both hit cells and returns to hunt mode
        sunk_history = (((0, 0), "hit", None), ((0, 1), "sunk", 2))
        self.assertFalse(is_target_mode(sunk_history))

    def test_feature_vectors_are_bounded_and_exclude_tried_cells(self):
        history = (
            ((0, 0), "hit", None),
            ((0, 1), "hit", None),
            ((0, 3), "miss", None),
            ((5, 5), "sunk", 2),
            ((5, 6), "hit", None),
        )
        target_mode, features = compute_cell_features(history)
        self.assertTrue(target_mode)
        self.assertEqual(len(features), BOARD_SIZE * BOARD_SIZE - len(history))
        for cell, _, _ in history:
            self.assertNotIn(cell, features)

        for cell, vec in features.items():
            self.assertEqual(len(vec), NUM_FEATURES)
            for idx, val in enumerate(vec):
                self.assertGreaterEqual(val, 0.0, f"{FEATURE_NAMES[idx]} < 0 at {cell}")
                self.assertLessEqual(val, 1.0, f"{FEATURE_NAMES[idx]} > 1 at {cell}")

        # (0, 2) extends the horizontal hit run (0, 0)-(0, 1), so line_extension == 1.0
        idx_adj = FEATURE_NAMES.index("adjacent_hit")
        idx_line = FEATURE_NAMES.index("line_extension")
        self.assertEqual(features[(0, 2)][idx_adj], 1.0)
        self.assertEqual(features[(0, 2)][idx_line], 1.0)

    def test_human_prior_smoothing_bounds_and_empty_default(self):
        empty_prior = smooth_human_prior([])
        self.assertEqual(len(empty_prior), BOARD_SIZE)
        self.assertTrue(all(v == DEFAULT_HUMAN_PRIOR for row in empty_prior for v in row))

        layout = [
            [(0, 0), (0, 1), (0, 2), (0, 3), (0, 4)],
            [(1, 0), (1, 1), (1, 2), (1, 3)],
            [(2, 0), (2, 1), (2, 2)],
            [(3, 0), (3, 1), (3, 2)],
            [(4, 0), (4, 1)],
        ]
        prior = smooth_human_prior([layout, layout], alpha=1.0)
        # Occupied cell appears in 2/2 games -> (2 + 1) / (2 + 2) = 0.75
        self.assertAlmostEqual(prior[0][0], 0.75)
        # Unoccupied cell appears in 0/2 games -> (0 + 1) / (2 + 2) = 0.25
        self.assertAlmostEqual(prior[9][9], 0.25)

        with self.assertRaises(ValueError):
            heatmap_to_human_prior([[0] * BOARD_SIZE for _ in range(BOARD_SIZE)], 1, alpha=0.0)


class ChromosomeAndPolicyTests(unittest.TestCase):
    def test_chromosome_validation_normalization_and_serialization(self):
        chrom = Chromosome.from_vector([2.0] * CHROMOSOME_LENGTH, normalize=True, clamp=True)
        hunt_norm = sum(w * w for w in chrom.hunt_weights) ** 0.5
        target_norm = sum(w * w for w in chrom.target_weights) ** 0.5
        self.assertAlmostEqual(hunt_norm, 1.0)
        self.assertAlmostEqual(target_norm, 1.0)

        restored = Chromosome.from_dict(chrom.to_dict(), normalize=False)
        self.assertEqual(restored, chrom)

        with self.assertRaises(ValueError):
            Chromosome(hunt_weights=(1.5,) + (0.0,) * 7, target_weights=(0.0,) * 8)

    def test_load_default_champion_falls_back_cleanly_on_missing_or_bad_file(self):
        shipped = load_default_champion()
        self.assertEqual(len(shipped.to_vector()), CHROMOSOME_LENGTH)

        with TemporaryDirectory() as directory:
            missing = Path(directory) / "missing.json"
            self.assertEqual(load_default_champion(missing), FALLBACK_CHAMPION)

            corrupt = Path(directory) / "corrupt.json"
            corrupt.write_text("{not valid json", encoding="utf-8")
            self.assertEqual(load_default_champion(corrupt), FALLBACK_CHAMPION)

    def test_genetic_policy_switches_modes_and_meets_50ms_latency_target(self):
        # Hunt favors parity + edge_distance; target favors adjacent_hit
        chrom = Chromosome(
            hunt_weights=(0.0, 0.0, 0.0, 0.0, 0.8, 0.6, 0.0, 0.0),
            target_weights=(0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0),
        )
        policy = GeneticPolicy(chrom)

        # In hunt mode on an empty board, (4, 4) maximizes parity=1 and edge_distance=1
        self.assertIn(policy((), Random(11)), {(4, 4), (5, 5)})

        # In target mode with hit at (0, 0) and miss at (0, 1), only (1, 0) has adjacent_hit=1
        history = (((0, 0), "hit", None), ((0, 1), "miss", None))
        self.assertEqual(policy(history, Random(11)), (1, 0))

        # Full-game latency and legality check
        default_policy = GeneticPolicy()
        max_decision_ms = 0.0
        for seed in (101, 202, 303):
            board = build_random_board(Random(seed))
            rng = Random(seed + 1)
            shots = []
            seen = set()
            while not board.defeated:
                started = perf_counter()
                cell = default_policy(tuple(shots), rng)
                elapsed_ms = (perf_counter() - started) * 1000.0
                max_decision_ms = max(max_decision_ms, elapsed_ms)
                self.assertNotIn(cell, seen)
                seen.add(cell)
                outcome, sunk_len = board.receive_shot(cell)
                shots.append((cell, outcome, sunk_len))
            self.assertLessEqual(len(shots), BOARD_SIZE * BOARD_SIZE)

        self.assertLess(max_decision_ms, 50.0)

    def test_benchmark_and_summary_support_genetic_policy(self):
        runs = benchmark(
            layout_count=2,
            fleet_seed=17,
            targeting_seed=18,
            depth=1,
            sample_size=4,
            candidate_limit=2,
            policies=("density", "genetic"),
        )
        self.assertEqual(len(runs), 4)
        diffs = paired_shot_differences(runs, "genetic", "density")
        self.assertEqual(len(diffs), 2)
        summary = make_summary(runs)
        self.assertIn("| genetic |", summary)
        self.assertIn("Genetic minus density", summary)


if __name__ == "__main__":
    unittest.main()