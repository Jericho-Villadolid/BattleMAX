import argparse
import json
from math import ceil
from pathlib import Path
from random import Random
from statistics import mean, median

from benchmark import benchmark


FINAL_FLEET_SEED = 4201
FINAL_TARGETING_SEED = 4202
BOOTSTRAP_SEED = 4203
BOOTSTRAP_REPLICATES = 10_000
POLICIES = ("random", "greedy", "expectimax")


def paired_shot_differences(runs: list[dict]) -> list[int]:
    by_layout: dict[str, dict[str, int]] = {}
    for run in runs:
        shots = by_layout.setdefault(run["layout_id"], {})
        shots[run["policy"]] = run["shots_to_sink"]

    return [
        shots["expectimax"] - shots["greedy"]
        for shots in by_layout.values()
    ]


def bootstrap_interval(differences: list[int]) -> tuple[float, float]:
    rng = Random(BOOTSTRAP_SEED)
    estimates = sorted(
        mean(rng.choices(differences, k=len(differences)))
        for _ in range(BOOTSTRAP_REPLICATES)
    )
    lower = estimates[ceil(0.025 * len(estimates)) - 1]
    upper = estimates[ceil(0.975 * len(estimates)) - 1]
    return lower, upper


def make_summary(runs: list[dict]) -> str:
    lines = [
        "# BattleMAX held-out benchmark",
        "",
        "| Policy | Layouts | Mean shots | Median shots | Median decision (ms) | P95 decision (ms) |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]

    for policy in POLICIES:
        policy_runs = [run for run in runs if run["policy"] == policy]
        shots = [run["shots_to_sink"] for run in policy_runs]
        times_ms = sorted(
            elapsed * 1_000
            for run in policy_runs
            for elapsed in run["decision_seconds"]
        )
        p95_ms = times_ms[ceil(0.95 * len(times_ms)) - 1]
        lines.append(
            f"| {policy} | {len(shots)} | {mean(shots):.2f} | "
            f"{median(shots):.2f} | {median(times_ms):.3f} | {p95_ms:.3f} |"
        )

    differences = paired_shot_differences(runs)
    lower, upper = bootstrap_interval(differences)
    lines.extend([
        "",
        "| Paired comparison | Layouts | Mean difference (shots) | 95% bootstrap interval |",
        "| --- | ---: | ---: | ---: |",
        f"| Expectimax minus greedy | {len(differences)} | "
        f"{mean(differences):.2f} | [{lower:.2f}, {upper:.2f}] |",
        "",
        "Negative differences mean Expectimax used fewer shots.",
        "Decision times pool every shot, including extra shots after hits.",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the tuned policies on held-out fleets."
    )
    parser.add_argument("--tuning", type=Path, required=True)
    parser.add_argument("--layouts", type=int, default=100)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    if args.layouts < 2:
        parser.error("--layouts must be at least 2.")

    tuning = json.loads(args.tuning.read_text(encoding="utf-8"))
    settings = tuning["selected_settings"]
    if settings is None:
        parser.error("The tuning report has no selected settings.")
    if (
        tuning["fleet_seed"] == FINAL_FLEET_SEED
        or tuning["targeting_seed"] == FINAL_TARGETING_SEED
    ):
        parser.error("The final fleet and targeting seeds must differ from tuning.")

    runs = benchmark(
        layout_count=args.layouts,
        fleet_seed=FINAL_FLEET_SEED,
        targeting_seed=FINAL_TARGETING_SEED,
        **settings,
    )
    report = {
        "fleet_seed": FINAL_FLEET_SEED,
        "targeting_seed": FINAL_TARGETING_SEED,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "bootstrap_replicates": BOOTSTRAP_REPLICATES,
        "layout_count": args.layouts,
        "selected_settings": settings,
        "runs": runs,
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "benchmark-final.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    summary = make_summary(runs)
    (args.output_dir / "benchmark-summary.md").write_text(summary, encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()