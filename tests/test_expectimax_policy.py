import unittest

from ai.expectimax_policy import rank_shots


class ExpectimaxTests(unittest.TestCase):
    def test_two_shot_search_matches_hand_calculation(self):
        a, b, c = (0, 0), (0, 1), (1, 0)
        d, e = (2, 0), (2, 1)
        layouts = (
            (frozenset({a, b}),),
            (frozenset({a, c}),),
            (frozenset({d, e}),),
        )

        ranked = rank_shots(layouts, frozenset(), depth=2, candidate_limit=5)
        costs = dict(ranked)

        self.assertEqual(ranked[0][0], a)
        self.assertAlmostEqual(costs[a], 8 / 3)
        self.assertAlmostEqual(costs[d], 3)

    def test_final_shot_has_no_remaining_cost(self):
        cell = (0, 0)
        layouts = ((frozenset({cell}),),)

        self.assertEqual(rank_shots(layouts, frozenset()), [(cell, 1.0)])