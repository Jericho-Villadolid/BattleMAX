"""Offline Genetic Algorithm training CLI for BattleMAX."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from ai.evolution import GAConfig, evolve_offline
from ai.features import FEATURE_NAMES


def save_training_report(path: Path, report: dict) -> Path:
    """Atomically write the champion and full training log to JSON."""
    temporary_path: Path | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as output:
            temporary_path = Path(output.name)
            json.dump(report, output, indent=2)
            output.write("\n")
        temporary_path.replace(path)
        return path
    except OSError:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def train(
    *,
    population: int = 36,
    generations: int = 80,
    layouts: int = 50,
    validation_layouts: int = 50,
    champion_eval_layouts: int = 200,
    patience: int = 15,
    seed: int = 4501,
    verbose: bool = True,
) -> dict:
    """Run offline GA training and return a JSON-serializable report."""
    config = GAConfig(
        population_size=population,
        generations=generations,
        layouts_per_generation=layouts,
        validation_layouts=validation_layouts,
        champion_eval_layouts=champion_eval_layouts,
        early_stopping_patience=patience,
    )

    def on_generation(log: dict) -> None:
        if not verbose:
            return
        val_str = (
            f" | val_acc={log['validation_fitness']:.4f} val_shots={log['validation_mean_shots']:.2f}"
            if log["validation_fitness"] is not None
            else ""
        )
        print(
            f"Gen {log['generation']:3d}/{config.generations}: "
            f"best_acc={log['best_fitness']:.4f} | mean_shots={log['best_mean_shots']:.2f}"
            f"{val_str}",
            flush=True,
        )

    result = evolve_offline(config, seed=seed, progress_callback=on_generation)
    champion = result["champion"]
    metrics = result["champion_metrics"]

    report = {
        "schema_version": 2,
        "seed": seed,
        "feature_names": list(FEATURE_NAMES),
        "config": asdict(config),
        "champion": champion.to_dict(),
        "hunt_weights": list(champion.hunt_weights),
        "target_weights": list(champion.target_weights),
        "final_evaluation": metrics,
        "generations_completed": result["generations_completed"],
        "stopped_early": result["stopped_early"],
        "training_log": result["history"],
    }
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Train the 16-weight Genetic Algorithm Battleship targeting policy."
    )
    parser.add_argument("--population", type=int, default=36)
    parser.add_argument("--generations", type=int, default=80)
    parser.add_argument("--layouts", type=int, default=50)
    parser.add_argument("--validation-layouts", type=int, default=50)
    parser.add_argument("--champion-eval-layouts", type=int, default=200)
    parser.add_argument("--patience", type=int, default=15)
    parser.add_argument("--seed", type=int, default=4501)
    parser.add_argument(
        "--output", type=Path, default=Path("ai/genetic_strategy.json")
    )
    args = parser.parse_args(argv)

    if min(args.population, args.generations, args.layouts) < 1:
        parser.error("--population, --generations, and --layouts must be positive.")
    if args.population < 2:
        parser.error("--population must be at least 2.")

    report = train(
        population=args.population,
        generations=args.generations,
        layouts=args.layouts,
        validation_layouts=args.validation_layouts,
        champion_eval_layouts=args.champion_eval_layouts,
        patience=args.patience,
        seed=args.seed,
        verbose=True,
    )
    save_training_report(args.output, report)
    metrics = report["final_evaluation"]
    print(
        f"Saved champion to {args.output} "
        f"(eval {metrics['eval_layouts']} layouts: "
        f"mean_accuracy={metrics['mean_accuracy']:.4f}, "
        f"mean_shots={metrics['mean_shots']:.2f})",
        flush=True,
    )


if __name__ == "__main__":
    main()