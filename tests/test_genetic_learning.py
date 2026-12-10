from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from random import Random
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ai.evolution import (
    GAConfig,
    blx_alpha_crossover,
    evolve_offline,
    evolve_online_budget,
    gaussian_mutate,
    should_promote,
    to_layout,
    tournament_select,
)
from ai.genetic_learning import GeneticLearning
from ai.genetic_persistence import (
    MAX_ARCHIVE_SIZE,
    GeneticState,
    GeneticStateStore,
    load_genetic_state,
    save_genetic_state,
)
from ai.genetic_policy import Chromosome, load_default_champion
from config import BOARD_SIZE, FLEET
from experiments.adaptation_experiment import (
    build_biased_human_layout,
    run_adaptation_curve,
    run_feature_ablation,
)
from game.engine import Match
from game.placement import build_random_board
from train_genetic import save_training_report, train


def make_completed_match(player_seed: int = 23, computer_seed: int = 34) -> tuple[Match, tuple]:
    player = build_random_board(Random(player_seed))
    computer = build_random_board(Random(computer_seed))
    match = Match(player, computer)
    expected_fleet = tuple(tuple(ship) for ship in player.ships)

    player_miss = min(
        (r, c) for r in range(BOARD_SIZE) for c in range(BOARD_SIZE)
        if (r, c) not in computer.occupied_cells
    )
    computer_miss = min(
        (r, c) for r in range(BOARD_SIZE) for c in range(BOARD_SIZE)
        if (r, c) not in player.occupied_cells
    )
    match.fire(0, player_miss)
    match.fire(1, min(player.occupied_cells))
    match.fire(1, computer_miss)
    for cell in sorted(computer.occupied_cells):
        match.fire(0, cell)
    return match, expected_fleet


class EvolutionOperatorsTests(unittest.TestCase):
    def test_selection_crossover_and_mutation_maintain_valid_chromosomes(self):
        rng = Random(42)
        c1 = Chromosome.random(rng)
        c2 = Chromosome.random(rng)
        winner = tournament_select([(c1, 0.25), (c2, 0.40)], k=2, rng=rng)
        self.assertEqual(winner, c2)

        child = blx_alpha_crossover(c1, c2, rng, alpha=0.3)
        mutated = gaussian_mutate(child, rng, prob=1.0, sigma=0.15)
        for chrom in (child, mutated):
            self.assertTrue(all(-1.0 <= g <= 1.0 for g in chrom.to_vector()))
            self.assertAlmostEqual(sum(w * w for w in chrom.hunt_weights) ** 0.5, 1.0)
            self.assertAlmostEqual(sum(w * w for w in chrom.target_weights) ** 0.5, 1.0)

    def test_offline_evolution_is_deterministic_and_returns_valid_champion(self):
        cfg = GAConfig(
            population_size=4,
            generations=2,
            layouts_per_generation=3,
            validation_layouts=3,
            champion_eval_layouts=4,
            early_stopping_patience=5,
        )
        run_a = evolve_offline(cfg, seed=77)
        run_b = evolve_offline(cfg, seed=77)
        self.assertEqual(run_a["champion"], run_b["champion"])
        self.assertEqual(run_a["history"], run_b["history"])
        self.assertEqual(run_a["generations_completed"], 2)

    def test_promotion_gate_rejects_inferior_or_regressing_challenger(self):
        rng = Random(99)
        arch_layouts = [to_layout(build_random_board(rng)) for _ in range(4)]
        rand_layouts = [to_layout(build_random_board(rng)) for _ in range(4)]

        incumbent = load_default_champion()
        # Same chromosome cannot strictly improve archived accuracy
        promoted_same, _ = should_promote(
            incumbent, incumbent, arch_layouts, rand_layouts, seed=123
        )
        self.assertFalse(promoted_same)

        # Deliberately poor inverse chromosome should be rejected
        terrible = Chromosome(
            hunt_weights=tuple(-w for w in incumbent.hunt_weights),
            target_weights=tuple(-w for w in incumbent.target_weights),
        )
        promoted_bad, details = should_promote(
            incumbent, terrible, arch_layouts, rand_layouts, seed=123
        )
        self.assertFalse(promoted_bad)
        self.assertIn("random_shot_delta", details)


class PersistenceAndOnlineLearningTests(unittest.TestCase):
    def test_match_completed_fleet_requires_finished_game(self):
        in_progress = Match(build_random_board(Random(1)), build_random_board(Random(2)))
        with self.assertRaises(ValueError):
            in_progress.completed_fleet(0)

        finished, expected_fleet = make_completed_match()
        self.assertEqual(finished.completed_fleet(0), expected_fleet)
        with self.assertRaises(ValueError):
            finished.completed_fleet(2)

    def test_atomic_persistence_corrupt_fallback_and_fifo_archive_cap(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "genetic_state.json"
            # Missing file falls back to default champion
            initial = load_genetic_state(path)
            self.assertEqual(initial.champion, load_default_champion())
            self.assertEqual(initial.games_observed, 0)

            # Corrupt file falls back cleanly
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{corrupt", encoding="utf-8")
            self.assertEqual(load_genetic_state(path).champion, load_default_champion())

            # Archive enforces MAX_ARCHIVE_SIZE=100 FIFO and updates heatmap
            state = GeneticState.default()
            rng = Random(15)
            for _ in range(MAX_ARCHIVE_SIZE + 5):
                state.add_layout(build_random_board(rng))

            self.assertEqual(len(state.layout_archive), MAX_ARCHIVE_SIZE)
            self.assertEqual(state.games_observed, MAX_ARCHIVE_SIZE + 5)
            self.assertEqual(
                sum(sum(row) for row in state.placement_heatmap),
                (MAX_ARCHIVE_SIZE + 5) * sum(FLEET),
            )

            save_genetic_state(state, path)
            # No leftover temp files in directory
            self.assertEqual(list(path.parent.iterdir()), [path])
            reloaded = load_genetic_state(path)
            self.assertEqual(reloaded.games_observed, MAX_ARCHIVE_SIZE + 5)
            self.assertEqual(len(reloaded.layout_archive), MAX_ARCHIVE_SIZE)

    def test_store_records_completed_match_and_is_thread_safe(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "genetic_state.json"
            learner = GeneticLearning(path)

            in_progress = Match(build_random_board(Random(5)), build_random_board(Random(6)))
            with self.assertRaises(ValueError):
                learner.record_match(in_progress)
            self.assertFalse(path.exists())

            matches = [make_completed_match(10 + i, 50 + i)[0] for i in range(4)]
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [
                    pool.submit(
                        learner.record_match,
                        m,
                        time_budget_seconds=0.5,
                        evolve=(idx == 0),
                    )
                    for idx, m in enumerate(matches)
                ]
                results = [f.result() for f in futures]

            self.assertEqual(len(results), 4)
            final_state = load_genetic_state(path)
            self.assertEqual(final_state.games_observed, 4)
            self.assertEqual(len(final_state.layout_archive), 4)
            self.assertEqual(len(final_state.prequential_log), 4)
            # Policy constructed from updated store uses the learned human prior
            policy = learner.policy()
            self.assertIsNotNone(policy.human_prior)

    def test_online_budget_respects_archive_and_time_limit(self):
        rng = Random(88)
        archive = [to_layout(build_random_board(rng)) for _ in range(6)]
        incumbent = load_default_champion()
        res = evolve_online_budget(
            incumbent,
            [incumbent],
            archive,
            seed=303,
            time_budget_seconds=1.0,
            max_generations=2,
            population_size=6,
            batch_size=6,
            random_val_size=6,
        )
        self.assertIn("promoted", res)
        self.assertGreaterEqual(res["generations_run"], 1)


class TrainingAndExperimentTests(unittest.TestCase):
    def test_train_report_and_ablation_pipeline(self):
        with TemporaryDirectory() as directory:
            out_path = Path(directory) / "strategy.json"
            report = train(
                population=4,
                generations=1,
                layouts=2,
                validation_layouts=2,
                champion_eval_layouts=2,
                patience=2,
                seed=19,
                verbose=False,
            )
            save_training_report(out_path, report)
            loaded = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["schema_version"], 2)
            self.assertEqual(len(loaded["hunt_weights"]), 8)
            self.assertEqual(len(loaded["target_weights"]), 8)

        champion = load_default_champion()
        biased = build_biased_human_layout(Random(7))
        self.assertEqual(len(biased), len(FLEET))

        curve = run_adaptation_curve(
            games=4,
            seed=21,
            base_champion=champion,
            online_evolve_every=2,
            online_time_budget=0.5,
        )
        self.assertEqual(curve["games"], 4)
        self.assertEqual(len(curve["with_human_prior"]["per_game"]), 4)

        ablation = run_feature_ablation(champion=champion, eval_games=4, seed=21)
        self.assertEqual(len(ablation), 9)

    def test_cli_accepts_genetic_opponent(self):
        main_file = Path(__file__).resolve().parents[1] / "main.py"
        result = subprocess.run(
            [sys.executable, str(main_file), "--opponent", "genetic"],
            input="R\nA1\n",
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Targeting grid", result.stdout)


if __name__ == "__main__":
    unittest.main()