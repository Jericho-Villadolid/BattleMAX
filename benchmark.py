import argparse
import json
from pathlib import Path
from random import Random
from time import perf_counter

from ai.belief_state import Shot
from ai.density_policy import choose_density_shot
from ai.expectimax_policy import ExpectimaxPolicy
from ai.features import is_target_mode
from ai.genetic_policy import GeneticPolicy
from ai.greedy_policy import GreedyPolicy
from ai.random_policy import choose_random_shot
from config import FLEET
from game.placement import build_random_board


ALL_POLICIES = ("random", "density", "greedy", "expectimax", "genetic")
FLEET_CELLS = sum(FLEET)


def run_policy(policy, layout_seed: int, targeting_seed: int) -> dict:
    board = build_random_board(Random(layout_seed))
    targeting_rng = Random(targeting_seed)
    history: list[Shot] = []
    decision_seconds: list[float] = []
    hunt_hits = 0
    hunt_shots = 0
    target_hits = 0
    target_shots = 0

    while not board.defeated:
        observed_shots = tuple(history)
        in_target = is_target_mode(observed_shots)
        started = perf_counter()
        cell = policy(observed_shots, targeting_rng)
        decision_seconds.append(perf_counter() - started)

        outcome, sunk_length = board.receive_shot(cell)
        history.append((cell, outcome, sunk_length))

        is_hit = outcome != "miss"
        if in_target:
            target_shots += 1
            if is_hit:
                target_hits += 1
        else:
            hunt_shots += 1
            if is_hit:
                hunt_hits += 1

    shots_to_sink = len(history)
    return {
        "shots_to_sink": shots_to_sink,
        "accuracy": FLEET_CELLS / shots_to_sink,
        "hunt_hits": hunt_hits,
        "hunt_shots": hunt_shots,
        "target_hits": target_hits,
        "target_shots": target_shots,
        "decision_seconds": decision_seconds,
        # Decisions where the sampler found no compatible fleet and the policy
        # fired at random instead. Policies without a sampler report zero.
        "fallback_decisions": getattr(policy, "fallbacks", 0),
        # Decisions where the sampler found no compatible fleet and the policy
        # fired at random instead. Policies without a sampler report zero.
        "fallback_decisions": getattr(policy, "fallbacks", 0),
    }


def benchmark(
    *,
    layout_count: int,
    fleet_seed: int,
    targeting_seed: int,
    depth: int,
    sample_size: int,
    candidate_limit: int,
    policies: tuple[str, ...] = ALL_POLICIES,
    start: int = 0,
    
    ) -> list[dict]:
    """Run layouts ``start`` to ``layout_count - 1`` of the seeded sequence."""
    """Run layouts ``start`` to ``layout_count - 1`` of the seeded sequence."""
    fleet_rng = Random(fleet_seed)
    targeting_rng = Random(targeting_seed)
    results = []

    for index in range(layout_count):
        layout_seed = fleet_rng.getrandbits(64)
        policy_seed = targeting_rng.getrandbits(64)
        if index < start:
            continue
        if index < start:
            continue
        greedy_settings = {"sample_size": sample_size}
        expectimax_settings = {
            "depth": depth,
            "sample_size": sample_size,
            "candidate_limit": candidate_limit,
        }
        available = {
            "random": (choose_random_shot, {}),
            "density": (choose_density_shot, {}),
            "greedy": (GreedyPolicy(**greedy_settings), greedy_settings),
            "expectimax": (ExpectimaxPolicy(**expectimax_settings), expectimax_settings),
            "genetic": (GeneticPolicy(), {}),
        }
        selected = tuple(
            (name, *available[name]) for name in ALL_POLICIES if name in policies
        )

        for name, policy, settings in selected:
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
    parser.add_argument(
        "--policies",
        nargs="+",
        choices=ALL_POLICIES,
        default=list(ALL_POLICIES),
    )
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
        policies=tuple(args.policies),
    )
    report = {
        "fleet_seed": args.fleet_seed,
        "targeting_seed": args.targeting_seed,
        "runs": results,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
