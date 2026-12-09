import argparse
import json
from math import ceil
from pathlib import Path
from platform import platform, python_version
from random import Random
from statistics import mean, median

from ai.expectimax_policy import BRANCH_REFILL_TARGET
from benchmark import POLICIES, benchmark


FINAL_FLEET_SEED = 4201
FINAL_TARGETING_SEED = 4202
BOOTSTRAP_SEED = 4203
BOOTSTRAP_REPLICATES = 10_000


def paired_shot_differences(runs: list[dict], baseline: str = "greedy") -> list[int]:
    by_layout: dict[str, dict[str, int]] = {}
    for run in runs:
        shots = by_layout.setdefault(run["layout_id"], {})
        shots[run["policy"]] = run["shots_to_sink"]

    return [
        shots["expectimax"] - shots[baseline]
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
        "| Policy | Layouts | Mean shots | Median shots | Median decision (ms) | P95 decision (ms) | Density fallback | Random fallback | Decisions with ≤3 distinct fleets |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    policies = tuple(dict.fromkeys(run["policy"] for run in runs))
    for policy in policies:
        policy_runs = [run for run in runs if run["policy"] == policy]
        shots = [run["shots_to_sink"] for run in policy_runs]
        times_ms = sorted(
            elapsed * 1_000
            for run in policy_runs
            for elapsed in run["decision_seconds"]
        )
        p95_ms = times_ms[ceil(0.95 * len(times_ms)) - 1]
        total = len(times_ms)
        fallbacks = [
            sum(run["fallback_counts"].get(kind, 0) for run in policy_runs) / total
            for kind in ("density", "random")
        ]
        distinct = [count for run in policy_runs for count in run["distinct_layouts"]]
        small = "—"
        if distinct:
            small = f"{sum(count <= 3 for count in distinct) / len(distinct):.2%}"
        lines.append(
            f"| {policy} | {len(shots)} | {mean(shots):.2f} | "
            f"{median(shots):.2f} | {median(times_ms):.3f} | {p95_ms:.3f} | "
            f"{fallbacks[0]:.2%} | {fallbacks[1]:.2%} | {small} |"
        )

    lines.extend([
        "",
        "| Paired comparison | Layouts | Mean difference (shots) | 95% bootstrap interval |",
        "| --- | ---: | ---: | ---: |",
    ])
    for baseline in ("greedy", "density", "expectimax-legacy"):
        if baseline not in policies:
            continue
        differences = paired_shot_differences(runs, baseline)
        lower, upper = bootstrap_interval(differences)
        lines.append(
            f"| Expectimax minus {baseline} | {len(differences)} | "
            f"{mean(differences):.2f} | [{lower:.2f}, {upper:.2f}] |"
        )
    lines.extend([
        "",
        "Negative differences mean Expectimax used fewer shots.",
        "Decision times and fallback rates pool all shots.",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the tuned policies on held-out fleets."
    )
    parser.add_argument("--tuning", type=Path, required=True)
    parser.add_argument("--layouts", type=int, default=100)
    parser.add_argument("--compare-branch-refill", action="store_true")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    if args.layouts < 2:
        parser.error("--layouts must be at least 2.")

    tuning = json.loads(args.tuning.read_text(encoding="utf-8"))
    settings = tuning["selected_settings"]
    if settings is None:
        parser.error("The tuning report has no selected settings.")
    fleet_seed, targeting_seed = (
        (4301, 4302) if args.compare_branch_refill else (FINAL_FLEET_SEED, FINAL_TARGETING_SEED)
    )
    if tuning["fleet_seed"] == fleet_seed or tuning["targeting_seed"] == targeting_seed:
        parser.error("The final fleet and targeting seeds must differ from tuning.")

    settings = {
        **settings,
        "branch_sample_size": (
            BRANCH_REFILL_TARGET
            if args.compare_branch_refill
            else settings.get("branch_sample_size", 0)
        ),
    }
    policy_names = (*POLICIES, "expectimax-legacy") if args.compare_branch_refill else POLICIES
    runs = benchmark(
        layout_count=args.layouts,
        fleet_seed=fleet_seed,
        targeting_seed=targeting_seed,
        policy_names=policy_names,
        **settings,
    )
    report = {
        "fleet_seed": fleet_seed,
        "targeting_seed": targeting_seed,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "bootstrap_replicates": BOOTSTRAP_REPLICATES,
        "layout_count": args.layouts,
        "runtime": {"python": python_version(), "platform": platform()},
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