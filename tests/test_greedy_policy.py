import unittest
from random import Random
from unittest.mock import patch

from ai.greedy_policy import GreedyPolicy


class GreedyPolicyTests(unittest.TestCase):
    @patch("ai.greedy_policy.sample_layouts")
    def test_refreshes_an_eliminated_sample_and_targets_a_sink(self, sample_layouts):
        horizontal = (frozenset({(0, 0), (0, 1)}),)
        vertical = (frozenset({(0, 0), (1, 0)}),)
        sample_layouts.side_effect = [[horizontal], [vertical]]

        policy = GreedyPolicy()
        rng = Random(17)

        self.assertEqual(policy((), rng), (0, 0))

        history = (
            ((0, 0), "hit", None),
            ((0, 1), "miss", None),
        )
        self.assertEqual(policy(history, rng), (1, 0))
        self.assertEqual(sample_layouts.call_count, 2)
        self.assertEqual(sample_layouts.call_args.args[2], history)