import unittest
from random import Random

from ai.expectimax_policy import ExpectimaxPolicy
from ai.greedy_policy import GreedyPolicy
from game.placement import build_random_board


def play(policy, seed):
    board = build_random_board(Random(seed))
    rng = Random(seed + 1)
    history = []
    while not board.defeated:
        cell = policy(tuple(history), rng)
        outcome, length = board.receive_shot(cell)
        history.append((cell, outcome, length))
    return history


class PolicyRobustnessTests(unittest.TestCase):
    def test_sampled_policies_never_fall_back_to_random_on_seeded_games(self):
        for factory in (
            lambda: GreedyPolicy(sample_size=16),
            lambda: ExpectimaxPolicy(sample_size=8, candidate_limit=3),
        ):
            policy = factory()
            for seed in (0, 3):
                history = play(policy, seed)
                self.assertLess(len(history), 100)
            self.assertEqual(policy.fallbacks, 0)

    def test_one_policy_instance_can_play_two_matches(self):
        policy = GreedyPolicy(sample_size=16)
        first = play(policy, 0)
        second = play(policy, 1)

        self.assertLess(len(second), 100)
        self.assertEqual(policy.fallbacks, 0)
        self.assertGreater(len(first), 17)
