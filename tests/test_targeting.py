import unittest
from random import Random
from unittest.mock import patch

from ai.density_policy import choose_density_shot, placement_density
from ai.expectimax_policy import ExpectimaxPolicy
from ai.greedy_policy import GreedyPolicy
from benchmark import run_policy
from config import BOARD_SIZE


POLICIES = (
    (GreedyPolicy, "ai.greedy_policy.sample_layouts"),
    (ExpectimaxPolicy, "ai.expectimax_policy.sample_layouts"),
)


class SampledPolicyTests(unittest.TestCase):
    def test_tops_up_nonempty_pool_and_starts_fresh_after_history_is_reset(self):
        horizontal = (frozenset({(0, 0), (0, 1)}),)
        vertical = (frozenset({(0, 0), (1, 0)}),)
        for policy_type, target in POLICIES:
            with self.subTest(policy=policy_type.__name__), patch(target) as sample:
                sample.side_effect = [[horizontal, vertical], [vertical], [horizontal, vertical]]
                policy = policy_type(sample_size=2)
                rng = Random(17)
                policy((), rng)
                policy((((0, 1), "miss", None),), rng)
                self.assertEqual(sample.call_args.kwargs["sample_size"], 1)
                self.assertEqual(policy.last_sample_size, 2)
                self.assertEqual(policy.last_distinct_layouts, 1)

                policy((), rng)
                self.assertEqual(sample.call_args.kwargs["sample_size"], 2)
                self.assertEqual(policy.last_distinct_layouts, 2)

    def test_uses_and_reports_density_when_sampling_is_empty(self):
        for policy_type, target in POLICIES:
            with self.subTest(policy=policy_type.__name__), patch(target, return_value=[]):
                policy = policy_type()
                cell = policy((), Random(17))
                self.assertEqual(cell, choose_density_shot((), Random(17)))
                self.assertEqual(policy.last_fallback, "density")
                self.assertEqual(policy.last_sample_size, 0)

    def test_reports_random_as_last_resort_when_density_has_no_target(self):
        last = (BOARD_SIZE - 1, BOARD_SIZE - 1)
        history = tuple(
            ((row, col), "miss", None)
            for row in range(BOARD_SIZE)
            for col in range(BOARD_SIZE)
            if (row, col) != last
        )
        for policy_type, _ in POLICIES:
            with self.subTest(policy=policy_type.__name__):
                policy = policy_type()
                self.assertEqual(policy(history, Random(17)), last)
                self.assertEqual(policy.last_fallback, "random")

    def test_expectimax_can_select_unseen_high_density_target(self):
        with patch("ai.expectimax_policy.sample_layouts", return_value=[
            (frozenset({(0, 0), (0, 1)}),)
        ]):
            policy = ExpectimaxPolicy(sample_size=1)
            self.assertEqual(policy((), Random(17)), choose_density_shot((), Random(17)))
            self.assertIsNone(policy.last_fallback)

    def test_benchmark_records_fallbacks_and_pool_sizes(self):
        with patch("ai.greedy_policy.sample_layouts", return_value=[]):
            run = run_policy(GreedyPolicy(), layout_seed=23, targeting_seed=34)
        self.assertEqual(run["fallback_counts"], {"density": run["shots_to_sink"]})
        self.assertEqual(run["sample_sizes"], [0] * run["shots_to_sink"])
        self.assertEqual(run["distinct_layouts"], run["sample_sizes"])

    def test_late_match_full_pool_and_no_random_fallback_on_fixed_seed(self):
        for policy_type, _ in POLICIES:
            with self.subTest(policy=policy_type.__name__):
                settings = {"sample_size": 8}
                if policy_type is ExpectimaxPolicy:
                    settings["branch_sample_size"] = 8
                run = run_policy(policy_type(**settings), layout_seed=23, targeting_seed=34)
                self.assertEqual(run["sample_sizes"], [8] * run["shots_to_sink"])
                self.assertEqual(run["fallback_counts"], {})


class DensityTests(unittest.TestCase):
    def test_density_ignores_tried_cells_and_targets_hit_extensions(self):
        history = (((0, 0), "hit", None), ((0, 1), "miss", None))
        density = placement_density(history)
        self.assertNotIn((0, 0), density)
        self.assertNotIn((0, 1), density)
        row, col = choose_density_shot(history, Random(17))
        self.assertGreater(row, 0)
        self.assertEqual(col, 0)
