import unittest

from ai.belief_state import (
    LayoutPool,
    canonical_layout,
    compatible_layouts,
    enumerate_layouts,
    outcome_probabilities,
    sample_layouts,
)
from random import Random


class EnumerateLayoutsTests(unittest.TestCase):
    def test_length_two_ship_on_two_by_two_board(self):
        expected = {
            (frozenset({(0, 0), (0, 1)}),),
            (frozenset({(1, 0), (1, 1)}),),
            (frozenset({(0, 0), (1, 0)}),),
            (frozenset({(0, 1), (1, 1)}),),
        }
        layouts = list(enumerate_layouts(2, (2,)))

        self.assertCountEqual(layouts, expected)

    def test_equal_length_ships_are_counted_once(self):
        layouts = list(enumerate_layouts(2, (2, 2)))

        # The board can hold two horizontal ships or two vertical ships.
        self.assertEqual(len(layouts), 2)
        self.assertEqual(len({frozenset(layout) for layout in layouts}), 2)
        for first, second in layouts:
            self.assertTrue(first.isdisjoint(second))


class CompatibleLayoutsTests(unittest.TestCase):
    def test_hit_then_sink_identifies_the_ship(self):
        history = (
            ((0, 0), "hit", None),
            ((0, 1), "sunk", 2),
        )

        layouts = list(compatible_layouts(enumerate_layouts(2, (2,)), history))

        self.assertEqual(layouts, [(frozenset({(0, 0), (0, 1)}),)])

    def test_hit_and_miss_rule_out_the_top_row(self):
        history = (
            ((0, 0), "hit", None),
            ((0, 1), "miss", None),
        )

        layouts = list(compatible_layouts(enumerate_layouts(2, (2,)), history))

        self.assertEqual(layouts, [(frozenset({(0, 0), (1, 0)}),)])

    def test_sink_feedback_must_match_outcome_and_length(self):
        for outcome, sunk_length in (("hit", None), ("sunk", 1)):
            with self.subTest(outcome=outcome, sunk_length=sunk_length):
                history = (
                    ((0, 0), "hit", None),
                    ((0, 1), outcome, sunk_length),
                )

                layouts = list(
                    compatible_layouts(enumerate_layouts(2, (2,)), history)
                )

                self.assertEqual(layouts, [])


class OutcomeProbabilitiesTests(unittest.TestCase):
    def test_every_cell_has_equal_hit_and_miss_probability_before_a_shot(self):
        probabilities = outcome_probabilities(2, enumerate_layouts(2, (2,)), ())

        self.assertEqual(len(probabilities), 4)
        for outcomes in probabilities.values():
            self.assertEqual(outcomes, {("hit", None): 0.5, ("miss", None): 0.5})

    def test_hit_makes_adjacent_cells_possible_sinks(self):
        history = (((0, 0), "hit", None),)
        layouts = compatible_layouts(enumerate_layouts(2, (2,)), history)

        probabilities = outcome_probabilities(2, layouts, history)

        adjacent_outcomes = {("sunk", 2): 0.5, ("miss", None): 0.5}
        self.assertEqual(
            probabilities,
            {
                (0, 1): adjacent_outcomes,
                (1, 0): adjacent_outcomes,
                (1, 1): {("miss", None): 1.0},
            },
        )


class SampleLayoutsTests(unittest.TestCase):
    def test_seeded_samples_reproduce_observed_feedback(self):
        history = (
            ((0, 0), "hit", None),
            ((0, 1), "sunk", 2),
            ((1, 0), "miss", None),
        )
        args = (10, (5, 4, 3, 3, 2), history)

        first = sample_layouts(*args, Random(17), sample_size=8)
        second = sample_layouts(*args, Random(17), sample_size=8)

        self.assertEqual(len(first), 8)
        self.assertEqual(first, second)
        self.assertEqual(list(compatible_layouts(first, history)), first)

    def test_budget_can_stop_search_before_a_fleet_is_complete(self):
        layouts = sample_layouts(2, (2, 2), (), Random(17), node_budget=1)

        self.assertEqual(layouts, [])


FLEET = (5, 4, 3, 3, 2)


class SamplerQualityTests(unittest.TestCase):
    def test_samples_are_distinct_and_not_clones_of_one_prefix(self):
        samples = sample_layouts(10, FLEET, (), Random(1), sample_size=32)

        self.assertEqual(len(samples), 32)
        self.assertEqual(len(set(samples)), 32)
        for index in range(len(FLEET)):
            # The old single-pass search produced one carrier placement.
            self.assertGreater(len({layout[index] for layout in samples}), 10)

    def test_excluded_layouts_are_never_returned(self):
        first = sample_layouts(10, FLEET, (), Random(1), sample_size=16)
        second = sample_layouts(
            10, FLEET, (), Random(1), sample_size=16, exclude=first
        )

        self.assertFalse(set(first) & set(second))

    def test_sunk_ship_that_cannot_share_a_hit_is_found_quickly(self):
        # A hit beside a sunk 2-ship must belong to another ship. The search
        # has to reason from the observed cells instead of guessing blindly.
        history = (
            ((4, 3), "hit", None),
            ((4, 4), "sunk", 2),
            ((4, 5), "miss", None),
        )
        samples = sample_layouts(10, FLEET, history, Random(3), sample_size=8)

        self.assertEqual(len(samples), 8)
        self.assertEqual(list(compatible_layouts(samples, history)), samples)

    def test_true_layout_is_always_reachable_as_the_game_unfolds(self):
        from game.placement import build_random_board

        for seed in range(3):
            board = build_random_board(Random(seed))
            truth = canonical_layout(frozenset(ship) for ship in board.ships)
            rng = Random(seed)
            history = []
            for cell in rng.sample([(r, c) for r in range(10) for c in range(10)], 40):
                if board.defeated:
                    break
                outcome, length = board.receive_shot(cell)
                history.append((cell, outcome, length))
                found = sample_layouts(
                    10, FLEET, history, Random(seed), sample_size=4
                )
                self.assertTrue(found, f"seed {seed} lost every layout at shot {len(history)}")
                self.assertEqual(list(compatible_layouts([truth], history)), [truth])

    def test_canonical_layout_ignores_ship_order(self):
        a, b = frozenset({(0, 0), (0, 1)}), frozenset({(2, 0), (2, 1), (2, 2)})

        self.assertEqual(canonical_layout((a, b)), canonical_layout((b, a)))


class LayoutPoolTests(unittest.TestCase):
    def test_pool_is_topped_up_after_layouts_are_eliminated(self):
        pool = LayoutPool(10, FLEET, 16)
        rng = Random(5)
        self.assertEqual(len(pool.update((), rng)), 16)

        history = (((0, 0), "miss", None), ((5, 5), "miss", None))
        layouts = pool.update(history, rng)

        self.assertEqual(len(layouts), 16)
        self.assertEqual(list(compatible_layouts(layouts, history)), layouts)

    def test_pool_resets_for_a_new_match(self):
        pool = LayoutPool(10, FLEET, 8)
        rng = Random(5)
        history = tuple(((0, col), "miss", None) for col in range(10))
        pool.update(history, rng)

        layouts = pool.update((), rng)

        # Layouts shaped by the old match's misses would be missing row A.
        self.assertTrue(any(
            (0, col) in cell_set
            for layout in layouts for cell_set in layout for col in range(10)
        ))

    def test_empty_samples_are_counted_as_fallbacks(self):
        pool = LayoutPool(2, (2, 2), 4)
        impossible = (((0, 0), "miss", None), ((0, 1), "miss", None),
                      ((1, 0), "miss", None))

        self.assertEqual(pool.update(impossible, Random(1)), [])
        self.assertEqual(pool.empty_decisions, 1)
