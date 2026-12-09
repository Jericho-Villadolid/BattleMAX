import argparse
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from random import Random
from time import perf_counter

from ai.belief_state import Shot
from ai.density_policy import choose_density_shot
from ai.expectimax_policy import ExpectimaxPolicy
from ai.greedy_policy import GreedyPolicy
from ai.fleet_sample import FleetSample
from ai.genetic_policy import GeneticPolicy, load_strategy
from ai.random_policy import choose_random_shot
from game.placement import build_random_board


POLICIES = ("random", "density", "greedy", "expectimax")


def run_policy(policy, layout_seed: int, targeting_seed: int) -> dict:
    board = build_random_board(Random(layout_seed))
    targeting_rng = Random(targeting_seed)
    history: list[Shot] = []
    decision_seconds: list[float] = []
    sample_sizes: list[int] = []
    distinct_layouts: list[int] = []
    fallbacks: Counter[str] = Counter()

    while not board.defeated:
        observed_shots = tuple(history)
        started = perf_counter()
        cell = policy(observed_shots, targeting_rng)
        decision_seconds.append(perf_counter() - started)

        if isinstance(policy, FleetSample):
            sample_sizes.append(policy.last_sample_size)
            distinct_layouts.append(policy.last_distinct_layouts)
            if policy.last_fallback:
                fallbacks[policy.last_fallback] += 1

        outcome, sunk_length = board.receive_shot(cell)
        history.append((cell, outcome, sunk_length))

    return {
        "shots_to_sink": len(history),
        "decision_seconds": decision_seconds,
        "sample_sizes": sample_sizes,
        "distinct_layouts": distinct_layouts,
        "fallback_counts": dict(fallbacks),
    }


def benchmark(
    *,
    layout_count: int,
    fleet_seed: int,
    targeting_seed: int,
    depth: int,
    sample_size: int,
    candidate_limit: int,
    branch_sample_size: int = 0,
    policy_names: tuple[str, ...] = POLICIES,
) -> list[dict]:
    fleet_rng = Random(fleet_seed)
    targeting_rng = Random(targeting_seed)
    results = []
    genetic_settings = {
        "weights": asdict(load_strategy())
    } if "genetic" in policy_names else {}

    for _ in range(layout_count):
        layout_seed = fleet_rng.getrandbits(64)
        policy_seed = targeting_rng.getrandbits(64)
        greedy_settings = {"sample_size": sample_size}
        expectimax_settings = {
            "depth": depth,
            "sample_size": sample_size,
            "candidate_limit": candidate_limit,
            "branch_sample_size": branch_sample_size,
        }
        legacy_settings = {**expectimax_settings, "branch_sample_size": 0}
        policies = {
            "random": (lambda: choose_random_shot, {}),
            "density": (lambda: choose_density_shot, {}),
            "greedy": (lambda: GreedyPolicy(**greedy_settings), greedy_settings),
            "genetic": (GeneticPolicy, genetic_settings),
            "expectimax-legacy": (
                lambda: ExpectimaxPolicy(**legacy_settings), legacy_settings
            ),
            "expectimax": (
                lambda: ExpectimaxPolicy(**expectimax_settings), expectimax_settings
            ),
        }

        for name in policy_names:
            factory, settings = policies[name]
            policy = factory()
            results.append({
                "layout_id": f"{layout_seed:016x}",
                "layout_seed": layout_seed,
                "targeting_seed": policy_seed,
                "policy": name,
                "settings": settings,
                **run_policy(policy, layout_seed, policy_seed),
            })

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark BattleMAX targeting.")
    parser.add_argument("--layouts", type=int, required=True)
    parser.add_argument("--fleet-seed", type=int, required=True)
    parser.add_argument("--targeting-seed", type=int, required=True)
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--sample-size", type=int, default=32)
    parser.add_argument("--candidate-limit", type=int, default=6)
    parser.add_argument("--branch-sample-size", type=int, default=0)
    parser.add_argument("--policies", nargs="+", choices=(*POLICIES, "genetic"), default=POLICIES)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if min(args.layouts, args.depth, args.sample_size, args.candidate_limit) < 1:
        parser.error("Layout count and policy settings must be positive.")

    if args.branch_sample_size < 0:
        parser.error("--branch-sample-size must be nonnegative.")

    results = benchmark(
        layout_count=args.layouts,
        fleet_seed=args.fleet_seed,
        targeting_seed=args.targeting_seed,
        depth=args.depth,
        sample_size=args.sample_size,
        candidate_limit=args.candidate_limit,
        branch_sample_size=args.branch_sample_size,
        policy_names=tuple(args.policies),
    )
    report = {
        "fleet_seed": args.fleet_seed,
        "targeting_seed": args.targeting_seed,
        "runs": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()