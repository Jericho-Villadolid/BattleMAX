import argparse
import json
from math import ceil
from pathlib import Path
from statistics import mean

from benchmark import benchmark


TUNING_FLEET_SEED = 4101
TUNING_TARGETING_SEED = 4102


def tune(layout_count: int, branch_sample_size: int = 0) -> dict:
    trials = []

    for sample_size in (16, 32):
        for candidate_limit in (4, 6):
            settings = {
                "depth": 2,
                "sample_size": sample_size,
                "candidate_limit": candidate_limit,
                "branch_sample_size": branch_sample_size,
            }
            runs = benchmark(
                layout_count=layout_count,
                fleet_seed=TUNING_FLEET_SEED,
                targeting_seed=TUNING_TARGETING_SEED,
                policy_names=("expectimax",),
                **settings,
            )
            times = sorted(
                elapsed
                for run in runs
                for elapsed in run["decision_seconds"]
            )
            p95 = times[ceil(0.95 * len(times)) - 1]
            trials.append({
                "settings": settings,
                "mean_shots_to_sink": mean(
                    run["shots_to_sink"] for run in runs
                ),
                "p95_decision_seconds": p95,
                "runs": runs,
            })

    selected = min(
        trials,
        key=lambda trial: (
            trial["mean_shots_to_sink"],
            trial["settings"]["sample_size"],
            trial["settings"]["candidate_limit"],
        ),
    )

    return {
        "fleet_seed": TUNING_FLEET_SEED,
        "targeting_seed": TUNING_TARGETING_SEED,
        "layout_count": layout_count,
        "selected_settings": selected["settings"],
        "trials": trials,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Tune BattleMAX Expectimax.")
    parser.add_argument("--layouts", type=int, default=100)
    parser.add_argument("--branch-sample-size", type=int, default=0)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if args.layouts < 1:
        parser.error("--layouts must be positive.")

    if args.branch_sample_size < 0:
        parser.error("--branch-sample-size must be nonnegative.")

    report = tune(args.layouts, args.branch_sample_size)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    for trial in report["trials"]:
        settings = trial["settings"]
        print(
            f"sample={settings['sample_size']:2} "
            f"candidates={settings['candidate_limit']} "
            f"mean shots={trial['mean_shots_to_sink']:.2f} "
            f"p95={trial['p95_decision_seconds']:.4f} s"
        )

    print("Selected:", json.dumps(report["selected_settings"]))


if __name__ == "__main__":
    main()