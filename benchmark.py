import argparse
import json
from pathlib import Path
from random import Random
from time import perf_counter

from ai.belief_state import Shot
from ai.expectimax_policy import ExpectimaxPolicy
from ai.greedy_policy import GreedyPolicy
from ai.random_policy import choose_random_shot
from game.placement import build_random_board


def run_policy(policy, layout_seed: int, targeting_seed: int) -> dict:
    board = build_random_board(Random(layout_seed))
    targeting_rng = Random(targeting_seed)
    history: list[Shot] = []
    decision_seconds: list[float] = []

    while not board.defeated:
        observed_shots = tuple(history)
        started = perf_counter()
        cell = policy(observed_shots, targeting_rng)
        decision_seconds.append(perf_counter() - started)

        outcome, sunk_length = board.receive_shot(cell)
        history.append((cell, outcome, sunk_length))

    return {
        "shots_to_sink": len(history),
        "decision_seconds": decision_seconds,
    }


def benchmark(
    *,
    layout_count: int,
    fleet_seed: int,
    targeting_seed: int,
    depth: int,
    sample_size: int,
    candidate_limit: int,
) -> list[dict]:
    fleet_rng = Random(fleet_seed)
    targeting_rng = Random(targeting_seed)
    results = []

    for _ in range(layout_count):
        layout_seed = fleet_rng.getrandbits(64)
        policy_seed = targeting_rng.getrandbits(64)
        greedy_settings = {"sample_size": sample_size}
        expectimax_settings = {
            "depth": depth,
            "sample_size": sample_size,
            "candidate_limit": candidate_limit,
        }
        policies = (
            ("random", choose_random_shot, {}),
            ("greedy", GreedyPolicy(**greedy_settings), greedy_settings),
            (
                "expectimax",
                ExpectimaxPolicy(**expectimax_settings),
                expectimax_settings,
            ),
        )

        for name, policy, settings in policies:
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
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if min(args.layouts, args.depth, args.sample_size, args.candidate_limit) < 1:
        parser.error("Layout count and policy settings must be positive.")

    results = benchmark(
        layout_count=args.layouts,
        fleet_seed=args.fleet_seed,
        targeting_seed=args.targeting_seed,
        depth=args.depth,
        sample_size=args.sample_size,
        candidate_limit=args.candidate_limit,
    )
    report = {
        "fleet_seed": args.fleet_seed,
        "targeting_seed": args.targeting_seed,
        "runs": results,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()