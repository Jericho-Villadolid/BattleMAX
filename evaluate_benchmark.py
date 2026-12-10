import argparse
import json
from math import ceil
from pathlib import Path
from random import Random
from statistics import mean, median
from time import monotonic
from time import monotonic

from benchmark import ALL_POLICIES, FLEET_CELLS, benchmark


FINAL_FLEET_SEED = 4201
FINAL_TARGETING_SEED = 4202
BOOTSTRAP_SEED = 4203
BOOTSTRAP_REPLICATES = 10_000
LATENCY_TARGET_MS = 50.0
POLICIES = ("random", "density", "greedy", "expectimax", "genetic")
COMPARISONS = (
    ("expectimax", "greedy"),
    ("expectimax", "density"),
    ("greedy", "density"),
    ("genetic", "density"),
    ("genetic", "greedy"),
    ("genetic", "expectimax"),
)


def paired_shot_differences(
    runs: list[dict], first: str = "expectimax", second: str = "greedy"
) -> list[int]:
def paired_shot_differences(
    runs: list[dict], first: str = "expectimax", second: str = "greedy"
) -> list[int]:
    by_layout: dict[str, dict[str, int]] = {}
    for run in runs:
        shots = by_layout.setdefault(run["layout_id"], {})
        shots[run["policy"]] = run["shots_to_sink"]

    return [
        shots[first] - shots[second]
        for shots in by_layout.values()
        if first in shots and second in shots
    ]


def bootstrap_interval(differences: list[int | float]) -> tuple[float, float]:
    rng = Random(BOOTSTRAP_SEED)
    estimates = sorted(
        mean(rng.choices(differences, k=len(differences)))
        for _ in range(BOOTSTRAP_REPLICATES)
    )
    lower = estimates[ceil(0.025 * len(estimates)) - 1]
    upper = estimates[ceil(0.975 * len(estimates)) - 1]
    return lower, upper


def make_summary(runs: list[dict]) -> str:
    present_policies = [
        p for p in POLICIES if any(run["policy"] == p for run in runs)
    ]
    lines = [
        "# BattleMAX held-out benchmark",
        "",
        "| Policy | Layouts | Mean shots | Median shots | Mean accuracy | Hunt hit rate | Target hit rate | Median decision (ms) | P95 decision (ms) | Max decision (ms) | Random fallbacks |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for policy in present_policies:
        policy_runs = [run for run in runs if run["policy"] == policy]
        shots = [run["shots_to_sink"] for run in policy_runs]
        accuracies = [
            run.get("accuracy", FLEET_CELLS / run["shots_to_sink"])
            for run in policy_runs
        ]
        hunt_hits = sum(run.get("hunt_hits", 0) for run in policy_runs)
        hunt_shots = sum(run.get("hunt_shots", 0) for run in policy_runs)
        target_hits = sum(run.get("target_hits", 0) for run in policy_runs)
        target_shots = sum(run.get("target_shots", 0) for run in policy_runs)
        hunt_rate = f"{hunt_hits / hunt_shots:.1%}" if hunt_shots else "n/a"
        target_rate = f"{target_hits / target_shots:.1%}" if target_shots else "n/a"

        times_ms = sorted(
            elapsed * 1_000
            for run in policy_runs
            for elapsed in run["decision_seconds"]
        )
        p95_ms = times_ms[ceil(0.95 * len(times_ms)) - 1]
        max_ms = times_ms[-1]
        fallbacks = sum(run.get("fallback_decisions", 0) for run in policy_runs)
        decisions = len(times_ms)
        lines.append(
            f"| {policy} | {len(shots)} | {mean(shots):.2f} | "
            f"{median(shots):.2f} | {mean(accuracies):.4f} | {hunt_rate} | {target_rate} | "
            f"{median(times_ms):.3f} | {p95_ms:.3f} | {max_ms:.3f} | "
            f"{fallbacks} of {decisions} ({fallbacks / decisions:.1%}) |"
        )

    lines.extend([
        "",
        "| Paired comparison | Layouts | Mean difference (shots) | 95% bootstrap interval |",
        "| --- | ---: | ---: | ---: |",
    ])
    for first, second in COMPARISONS:
        differences = paired_shot_differences(runs, first, second)
        if not differences:
            continue
        lower, upper = bootstrap_interval(differences)
        lines.append(
            f"| {first.capitalize()} minus {second} | {len(differences)} | "
            f"| {first.capitalize()} minus {second} | {len(differences)} | "
            f"{mean(differences):.2f} | [{lower:.2f}, {upper:.2f}] |"
        )
    lines.extend([
        "",
        "Negative differences mean the first policy used fewer shots.",
        f"Latency target for interactive policies: P95 and max decision time <= {LATENCY_TARGET_MS:.0f} ms.",
        "Density is a sampler-free baseline that counts legal ship placements.",
        "Random fallbacks are decisions where a sampled policy found no compatible fleet.",
        "Decision times pool every shot, including extra shots after hits.",
    ])
    return "\n".join(lines) + "\n"


CHUNK = 5


def run_with_checkpoint(
    *, layouts: int, settings: dict, checkpoint: Path, time_limit: float | None
) -> list[dict] | None:
    """Run the final benchmark in chunks, resuming from a checkpoint file.

    Returns None when ``time_limit`` seconds elapse first; run the command
    again to continue where it stopped. Seeds make the layouts identical
    however many sessions the run takes.
    """
    key = {"layouts": layouts, "settings": settings, "policies": list(ALL_POLICIES)}
    runs: list[dict] = []
    if checkpoint.exists():
        saved = json.loads(checkpoint.read_text(encoding="utf-8"))
        if saved["key"] == key:
            runs = saved["runs"]
        else:
            print("Ignoring a checkpoint made with different settings.")

    started = monotonic()
    done = len(runs) // len(ALL_POLICIES)
    while done < layouts:
        if time_limit is not None and monotonic() - started > time_limit:
            print(f"Paused at {done}/{layouts} layouts; rerun to continue.")
            return None
        upto = min(done + CHUNK, layouts)
        runs.extend(
            benchmark(
                layout_count=upto,
                fleet_seed=FINAL_FLEET_SEED,
                targeting_seed=FINAL_TARGETING_SEED,
                start=done,
                **settings,
            )
        )
        done = upto
        checkpoint.parent.mkdir(parents=True, exist_ok=True)
        checkpoint.write_text(json.dumps({"key": key, "runs": runs}), encoding="utf-8")
    return runs


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the tuned policies on held-out fleets."
    )
    parser.add_argument("--tuning", type=Path, required=True)
    parser.add_argument("--layouts", type=int, default=100)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--time-limit",
        type=float,
        help="Pause after this many seconds; rerun the same command to resume.",
    )
    parser.add_argument(
        "--time-limit",
        type=float,
        help="Pause after this many seconds; rerun the same command to resume.",
    )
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
    if (
        tuning["fleet_seed"] == FINAL_FLEET_SEED
        or tuning["targeting_seed"] == FINAL_TARGETING_SEED
    ):
        parser.error("The final fleet and targeting seeds must differ from tuning.")

    checkpoint = args.output_dir / "benchmark-checkpoint.json"
    runs = run_with_checkpoint(
        layouts=args.layouts,
        settings=settings,
        checkpoint=checkpoint,
        time_limit=args.time_limit,
    )
    if runs is None:
        raise SystemExit(3)

    checkpoint = args.output_dir / "benchmark-checkpoint.json"
    runs = run_with_checkpoint(
        layouts=args.layouts,
        settings=settings,
        checkpoint=checkpoint,
        time_limit=args.time_limit,
    )
    if runs is None:
        raise SystemExit(3)

    report = {
        "fleet_seed": FINAL_FLEET_SEED,
        "targeting_seed": FINAL_TARGETING_SEED,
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
    checkpoint.unlink(missing_ok=True)
    checkpoint.unlink(missing_ok=True)
    print(summary)


if __name__ == "__main__":
    main()

