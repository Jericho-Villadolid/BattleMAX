import unittest

from ai.belief_state import (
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