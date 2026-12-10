"""Synthetic biased-human adaptation and leave-one-feature-out ablation experiment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from random import Random
from statistics import mean
import sys

# Allow direct invocation via `python experiments/adaptation_experiment.py`
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai.belief_state import Cell, Layout
from ai.evolution import (
    evolve_online_budget,
    evaluate_policy_on_layouts,
    generate_random_layouts,
    simulate_policy_on_layout,
    to_layout,
)
from ai.features import FEATURE_NAMES, NUM_FEATURES, smooth_human_prior
from ai.genetic_policy import Chromosome, GeneticPolicy, load_default_champion
from config import BOARD_SIZE, FLEET
from game.board import Board, can_place_ship, ship_cells


def build_biased_human_layout(rng: Random) -> Layout:
    """Generate an edge-heavy fleet with adjacent-ship bias simulating human habits."""
    board = Board()
    for ship_index, length in enumerate(FLEET):
        scored_options: list[tuple[float, Cell, str]] = []
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                for direction in ("H", "V"):
                    if not can_place_ship((row, col), length, direction, board.occupied_cells):
                        continue
                    cells = ship_cells((row, col), length, direction)
                    # Strong preference for outer edges (rows/cols 0 or BOARD_SIZE-1)
                    edge_cells = sum(
                        1
                        for r, c in cells
                        if r in (0, BOARD_SIZE - 1) or c in (0, BOARD_SIZE - 1)
                    )
                    # Preference for touching previously placed ships orthogonally
                    touching = 0
                    if ship_index > 0:
                        for r, c in cells:
                            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                                if (r + dr, c + dc) in board.occupied_cells:
                                    touching += 1
                    weight = 1.0 + 4.0 * edge_cells + 3.0 * touching
                    scored_options.append((weight, (row, col), direction))
        if not scored_options:
            raise ValueError(f"No legal placement for length-{length} ship.")
        weights = [item[0] for item in scored_options]
        chosen = rng.choices(scored_options, weights=weights, k=1)[0]
        board.place_ship(chosen[1], chosen[2])
    return to_layout(board)


def run_adaptation_curve(
    *,
    games: int,
    seed: int,
    base_champion: Chromosome,
    online_evolve_every: int = 5,
    online_time_budget: float = 1.5,
) -> dict:
    """Compare sequential prequential accuracy with vs. without human_prior adaptation."""
    layout_rng = Random(seed)
    targeting_rng = Random(seed + 1)
    layouts = [build_biased_human_layout(layout_rng) for _ in range(games)]
    targeting_seeds = [targeting_rng.getrandbits(64) for _ in range(games)]

    # Condition A: No human_prior (fixed baseline champion)
    no_prior_records: list[dict] = []
    base_policy = GeneticPolicy(base_champion, human_prior=None)
    for idx, (layout, t_seed) in enumerate(zip(layouts, targeting_seeds, strict=True), start=1):
        res = simulate_policy_on_layout(base_policy, layout, t_seed)
        no_prior_records.append({
            "game": idx,
            "shots": res["shots_to_sink"],
            "accuracy": res["accuracy"],
        })

    # Condition B: With human_prior + periodic online evolution
    archive: list[Layout] = []
    champion = base_champion
    population = [base_champion]
    with_prior_records: list[dict] = []
    promotions = 0

    for idx, (layout, t_seed) in enumerate(zip(layouts, targeting_seeds, strict=True), start=1):
        prior = smooth_human_prior(archive) if archive else None
        policy = GeneticPolicy(champion, human_prior=prior)
        res = simulate_policy_on_layout(policy, layout, t_seed)
        archive.append(layout)
        if len(archive) > 100:
            archive = archive[-100:]

        promoted = False
        if online_evolve_every > 0 and idx % online_evolve_every == 0:
            evo = evolve_online_budget(
                champion,
                population,
                archive,
                seed=seed + 10_000 + idx,
                time_budget_seconds=online_time_budget,
                max_generations=3,
                population_size=8,
                batch_size=12,
                random_val_size=12,
                human_prior=smooth_human_prior(archive),
            )
            promoted = bool(evo["promoted"])
            if promoted:
                promotions += 1
            champion = evo["champion"]
            population = list(evo["population"])

        with_prior_records.append({
            "game": idx,
            "shots": res["shots_to_sink"],
            "accuracy": res["accuracy"],
            "promoted": promoted,
        })

    half = max(1, games // 2)
    return {
        "games": games,
        "promotions": promotions,
        "without_human_prior": {
            "mean_accuracy": mean(r["accuracy"] for r in no_prior_records),
            "mean_shots": mean(r["shots"] for r in no_prior_records),
            "second_half_accuracy": mean(r["accuracy"] for r in no_prior_records[half:]),
            "second_half_shots": mean(r["shots"] for r in no_prior_records[half:]),
            "per_game": no_prior_records,
        },
        "with_human_prior": {
            "mean_accuracy": mean(r["accuracy"] for r in with_prior_records),
            "mean_shots": mean(r["shots"] for r in with_prior_records),
            "second_half_accuracy": mean(r["accuracy"] for r in with_prior_records[half:]),
            "second_half_shots": mean(r["shots"] for r in with_prior_records[half:]),
            "per_game": with_prior_records,
        },
    }


def run_feature_ablation(
    *,
    champion: Chromosome,
    eval_games: int,
    seed: int,
) -> list[dict]:
    """Leave-one-feature-out ablation across all 8 features on biased + random layouts."""
    rng = Random(seed + 500)
    # Build a synthetic prior from 30 biased layouts so human_prior ablation is active
    prior_layouts = [build_biased_human_layout(rng) for _ in range(30)]
    prior = smooth_human_prior(prior_layouts)

    n_biased = max(1, eval_games // 2)
    n_random = max(1, eval_games - n_biased)
    eval_layouts = [
        *[build_biased_human_layout(rng) for _ in range(n_biased)],
        *generate_random_layouts(n_random, rng),
    ]
    eval_seeds = [rng.getrandbits(64) for _ in range(len(eval_layouts))]

    full_metrics = evaluate_policy_on_layouts(
        champion, eval_layouts, eval_seeds, human_prior=prior
    )
    rows = [{
        "ablated_feature": "none (full model)",
        "mean_accuracy": full_metrics["mean_accuracy"],
        "mean_shots": full_metrics["mean_shots"],
        "delta_accuracy": 0.0,
        "delta_shots": 0.0,
    }]

    for idx, feature_name in enumerate(FEATURE_NAMES):
        hunt = list(champion.hunt_weights)
        target = list(champion.target_weights)
        hunt[idx] = 0.0
        target[idx] = 0.0
        ablated = Chromosome(
            hunt_weights=tuple(hunt),
            target_weights=tuple(target),
        ).normalized()
        metrics = evaluate_policy_on_layouts(
            ablated, eval_layouts, eval_seeds, human_prior=prior
        )
        rows.append({
            "ablated_feature": feature_name,
            "mean_accuracy": metrics["mean_accuracy"],
            "mean_shots": metrics["mean_shots"],
            "delta_accuracy": metrics["mean_accuracy"] - full_metrics["mean_accuracy"],
            "delta_shots": metrics["mean_shots"] - full_metrics["mean_shots"],
        })

    return rows


def format_markdown_summary(adaptation: dict, ablation: list[dict]) -> str:
    without = adaptation["without_human_prior"]
    with_p = adaptation["with_human_prior"]
    lines = [
        "# Genetic Algorithm Adaptation & Feature Ablation",
        "",
        "## Biased-Human Adaptation (Prequential Evaluation)",
        "",
        "| Condition | Games | Overall Mean Accuracy | Overall Mean Shots | Second-Half Accuracy | Second-Half Shots |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        (
            f"| Without `human_prior` | {adaptation['games']} | "
            f"{without['mean_accuracy']:.4f} | {without['mean_shots']:.2f} | "
            f"{without['second_half_accuracy']:.4f} | {without['second_half_shots']:.2f} |"
        ),
        (
            f"| With `human_prior` + online GA | {adaptation['games']} | "
            f"{with_p['mean_accuracy']:.4f} | {with_p['mean_shots']:.2f} | "
            f"{with_p['second_half_accuracy']:.4f} | {with_p['second_half_shots']:.2f} |"
        ),
        "",
        f"Online promotions accepted: {adaptation['promotions']}",
        "",
        "## Leave-One-Feature-Out Ablation",
        "",
        "| Ablated Feature | Mean Accuracy | Mean Shots | Delta Accuracy | Delta Shots |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in ablation:
        lines.append(
            f"| {row['ablated_feature']} | {row['mean_accuracy']:.4f} | "
            f"{row['mean_shots']:.2f} | {row['delta_accuracy']:+.4f} | {row['delta_shots']:+.2f} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Run synthetic biased-human adaptation and feature ablation."
    )
    parser.add_argument("--games", type=int, default=60)
    parser.add_argument("--seed", type=int, default=5101)
    parser.add_argument("--ablation-games", type=int, default=40)
    parser.add_argument(
        "--output-dir", type=Path, default=Path("benchmark-results/adaptation")
    )
    args = parser.parse_args(argv)

    if args.games < 2:
        parser.error("--games must be at least 2.")

    champion = load_default_champion()
    adaptation = run_adaptation_curve(
        games=args.games,
        seed=args.seed,
        base_champion=champion,
    )
    ablation = run_feature_ablation(
        champion=champion,
        eval_games=args.ablation_games,
        seed=args.seed,
    )

    report = {
        "seed": args.seed,
        "champion": champion.to_dict(),
        "adaptation": adaptation,
        "ablation": ablation,
    }
    summary = format_markdown_summary(adaptation, ablation)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "adaptation-results.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    (args.output_dir / "adaptation-summary.md").write_text(
        summary, encoding="utf-8"
    )
    print(summary)


if __name__ == "__main__":
    main()