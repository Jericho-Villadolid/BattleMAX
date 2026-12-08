import argparse
import json
from math import ceil
from pathlib import Path
from statistics import mean

from benchmark import benchmark


TUNING_FLEET_SEED = 4101
TUNING_TARGETING_SEED = 4102
TARGET_SECONDS = 0.5


def tune(layout_count: int) -> dict:
    trials = []

    for sample_size in (16, 32):
        for candidate_limit in (4, 6):
            settings = {
                "depth": 2,
                "sample_size": sample_size,
                "candidate_limit": candidate_limit,
            }
            runs = benchmark(
                layout_count=layout_count,
                fleet_seed=TUNING_FLEET_SEED,
                targeting_seed=TUNING_TARGETING_SEED,
                **settings,
            )
            expectimax_runs = [run for run in runs if run["policy"] == "expectimax"]
            times = sorted(
                elapsed
                for run in expectimax_runs
                for elapsed in run["decision_seconds"]
            )
            p95 = times[ceil(0.95 * len(times)) - 1]
            trials.append({
                "settings": settings,
                "mean_shots_to_sink": mean(
                    run["shots_to_sink"] for run in expectimax_runs
                ),
                "p95_decision_seconds": p95,
                "runs": runs,
            })

    eligible = [
        trial for trial in trials
        if trial["p95_decision_seconds"] <= TARGET_SECONDS
    ]
    selected = min(
        eligible,
        key=lambda trial: (
            trial["mean_shots_to_sink"],
            trial["p95_decision_seconds"],
        ),
        default=None,
    )

    return {
        "fleet_seed": TUNING_FLEET_SEED,
        "targeting_seed": TUNING_TARGETING_SEED,
        "layout_count": layout_count,
        "target_seconds": TARGET_SECONDS,
        "selected_settings": selected["settings"] if selected else None,
        "trials": trials,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Tune BattleMAX Expectimax.")
    parser.add_argument("--layouts", type=int, default=20)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if args.layouts < 1:
        parser.error("--layouts must be positive.")

    report = tune(args.layouts)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    for trial in report["trials"]:
        settings = trial["settings"]
        print(
            f"sample={settings['sample_size']:2} "
            f"candidates={settings['candidate_limit']} "
            f"mean shots={trial['mean_shots_to_sink']:.2f} "
            f"p95={trial['p95_decision_seconds']:.4f} s"
        )

    if report["selected_settings"] is None:
        raise SystemExit("No configuration met the 0.5-second p95 target.")

    print("Selected:", json.dumps(report["selected_settings"]))


if __name__ == "__main__":
    main()