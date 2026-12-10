import argparse
import json
from math import ceil, sqrt
from pathlib import Path
from statistics import mean, stdev

from benchmark import benchmark


TUNING_FLEET_SEED = 4101
TUNING_TARGETING_SEED = 4102
DEFAULT_TARGET_SECONDS = 0.5


def select_settings(trials: list[dict], target_seconds: float) -> dict | None:
    """Pick the cheapest configuration that is statistically tied for best.

    Only trials whose p95 decision time meets the target are eligible. Among
    those, any trial whose mean shots fall within one standard error of the
    best is considered tied, and the one that does the least work wins. This
    avoids chasing differences that are smaller than the noise.
    """
    eligible = [
        trial for trial in trials if trial["p95_decision_seconds"] <= target_seconds
    ]
    if not eligible:
        return None

    best = min(eligible, key=lambda trial: trial["mean_shots_to_sink"])
    threshold = best["mean_shots_to_sink"] + best["stderr_shots_to_sink"]
    tied = [t for t in eligible if t["mean_shots_to_sink"] <= threshold]
    return min(
        tied,
        key=lambda trial: (
            trial["settings"]["sample_size"] * trial["settings"]["candidate_limit"],
            trial["mean_shots_to_sink"],
        ),
    )


def tune(layout_count: int, target_seconds: float) -> dict:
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
                policies=("expectimax",),
                **settings,
            )
            shots = [run["shots_to_sink"] for run in runs]
            times = sorted(
                elapsed for run in runs for elapsed in run["decision_seconds"]
            )
            p95 = times[ceil(0.95 * len(times)) - 1]
            trials.append({
                "settings": settings,
                "mean_shots_to_sink": mean(shots),
                "stderr_shots_to_sink": (
                    stdev(shots) / sqrt(len(shots)) if len(shots) > 1 else 0.0
                ),
                "p95_decision_seconds": p95,
                "fallback_decisions": sum(run["fallback_decisions"] for run in runs),
                "runs": runs,
            })

    selected = select_settings(trials, target_seconds)
    return {
        "fleet_seed": TUNING_FLEET_SEED,
        "targeting_seed": TUNING_TARGETING_SEED,
        "layout_count": layout_count,
        "target_seconds": target_seconds,
        "selected_settings": selected["settings"] if selected else None,
        "trials": trials,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Tune BattleMAX Expectimax.")
    parser.add_argument("--layouts", type=int, default=30)
    parser.add_argument(
        "--target-seconds",
        type=float,
        default=DEFAULT_TARGET_SECONDS,
        help="p95 decision-time ceiling; eligibility depends on your hardware.",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if args.layouts < 2:
        parser.error("--layouts must be at least 2.")
    if args.target_seconds <= 0:
        parser.error("--target-seconds must be positive.")

    report = tune(args.layouts, args.target_seconds)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    for trial in report["trials"]:
        settings = trial["settings"]
        print(
            f"sample={settings['sample_size']:2} "
            f"candidates={settings['candidate_limit']} "
            f"mean shots={trial['mean_shots_to_sink']:.2f} "
            f"+/-{trial['stderr_shots_to_sink']:.2f} "
            f"p95={trial['p95_decision_seconds']:.4f} s"
        )

    if report["selected_settings"] is None:
        raise SystemExit(f"No configuration met the {args.target_seconds}-second p95 target.")

    print("Selected:", json.dumps(report["selected_settings"]))


if __name__ == "__main__":
    main()
