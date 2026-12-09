from random import Random
from statistics import mean
import unittest
from unittest.mock import Mock

from ai.genetic_policy import GeneticPolicy, Strategy, load_strategy, shot_features
from benchmark import run_policy
from config import BOARD_SIZE, FLEET
from game.placement import build_random_board
from train_genetic import crossover, mutate, shots_remaining, train, training_scenarios


class GeneticOperatorTests(unittest.TestCase):
    def test_crossover_combines_weight_genes(self):
        first = Strategy(1, 2, 3, 4, 5)
        second = Strategy(6, 7, 8, 9, 10)
        rng = Mock(spec=Random)
        rng.getrandbits.side_effect = [1, 0, 1, 0, 1]
        self.assertEqual(crossover(first, second, rng), Strategy(1, 7, 3, 9, 5))

    def test_mutation_adjusts_and_bounds_weights(self):
        rng = Mock(spec=Random)
        rng.random.side_effect = [0.1, 0.1, 0.9, 0.9, 0.9]
        rng.choice.side_effect = [4, -4]
        self.assertEqual(mutate(Strategy(18, 1, 3, 4, 5), rng), Strategy(20, 1, 3, 4, 5))

    def test_training_is_reproducible_and_uses_remaining_shots_as_fitness(self):
        report = train(2, fleet_seed=17, ga_seed=18, population_size=4, generations=1)
        self.assertEqual(report, train(2, 17, 18, 4, 1))
        opening, midgame = training_scenarios(2, 17)
        self.assertFalse(opening.history)
        self.assertTrue(midgame.history)
        board = build_random_board(Random(midgame.fleet_seed))
        for cell, outcome, sunk_length in midgame.history:
            self.assertEqual(board.receive_shot(cell), (outcome, sunk_length))
        strategy = Strategy(**report["weights"])
        self.assertEqual(
            report["best_per_generation"][-1],
            mean(shots_remaining(strategy, scenario) for scenario in (opening, midgame)),
        )
        self.assertLessEqual(report["best_per_generation"][-1], report["best_per_generation"][0])


class GeneticPolicyTests(unittest.TestCase):
    def test_arrangements_and_checkerboard_can_change_the_selected_shot(self):
        arrangement = GeneticPolicy(Strategy(1, 0, 1, 0, 0))
        parity = GeneticPolicy(Strategy(0, 1, 0, 0, 1))
        self.assertEqual(parity((), Random(17)), (0, 0))
        self.assertNotEqual(arrangement((), Random(17)), (0, 0))

    def test_proximity_favors_untried_cells_next_to_a_hit(self):
        history = (((0, 0), "hit", None), ((0, 1), "miss", None))
        policy = GeneticPolicy(Strategy(0, 0, 0, 1, 0))
        self.assertEqual(policy(history, Random(17)), (1, 0))
        targeting, features = shot_features(history)
        self.assertTrue(targeting)
        self.assertEqual(len(features), BOARD_SIZE ** 2 - 2)

    def test_confirmed_sink_clears_target_mode(self):
        history = (((0, 0), "hit", None), ((0, 1), "sunk", 2))
        targeting, features = shot_features(history)
        self.assertFalse(targeting)
        self.assertTrue(all(proximity == 0 for _, _, proximity, _ in features))

    def test_rejects_invalid_weights(self):
        with self.assertRaises(ValueError):
            Strategy(-1, 0, 0, 0, 0)

    def test_shipped_strategy_sinks_all_ships_using_only_legal_shots(self):
        policy = GeneticPolicy()
        self.assertEqual(policy.strategy, load_strategy())
        result = run_policy(policy, layout_seed=23, targeting_seed=34)
        self.assertGreaterEqual(result["shots_to_sink"], sum(FLEET))
        self.assertLessEqual(result["shots_to_sink"], BOARD_SIZE ** 2)
