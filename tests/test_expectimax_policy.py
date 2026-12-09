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
    def test_branch_refill_changes_cost_without_reweighting_parent_outcomes(self):
        a, b, c, d, e = ((0, col) for col in range(5))
        ab = (frozenset({a, b}),)
        cd = (frozenset({c, d}),)
        ae = (frozenset({a, e}),)
        calls = []

        def sample_branch(history, count):
            calls.append((history, count))
            if history == ((a, "hit", None),):
                return [ae, ae, ab]
            return []

        ranked = rank_shots(
            (ab, cd), frozenset(), depth=1, candidate_limit=1,
            branch_sample_size=8, branch_sampler=sample_branch,
        )
        self.assertEqual(ranked, [(a, 2.75)])
        self.assertCountEqual(calls, [
            (((a, "hit", None),), 7),
            (((a, "miss", None),), 7),
        ])

    def test_finished_branch_does_not_refill(self):
        cell = (0, 0)
        pool = ((frozenset({cell}),),)

        def sample_branch(history, count):
            self.fail("A sunk fleet requires no more draws.")

        self.assertEqual(
            rank_shots(
                pool, frozenset(), branch_sample_size=8, branch_sampler=sample_branch
            ),
            [(cell, 1.0)],
        )
