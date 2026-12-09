"""Train BattleMAX shot-scoring weights on reproducible simulated matches."""

import argparse
from dataclasses import asdict, astuple, dataclass
from functools import lru_cache
import json
from pathlib import Path
from random import Random
from statistics import mean

from ai.belief_state import Shot
from ai.density_policy import choose_density_shot
from ai.genetic_evolution import MIN_TRAINING_WEIGHTS, crossover, mutate, replay_shots
from ai.genetic_policy import MAX_WEIGHT, STRATEGY_PATH, Strategy
from game.placement import build_random_board


@dataclass(frozen=True)
class Scenario:
    fleet_seed: int
    history: tuple[Shot, ...] = ()


def training_scenarios(layout_count: int, fleet_seed: int) -> tuple[Scenario, ...]:
    rng = Random(fleet_seed)
    scenarios = []
    for index in range(layout_count):
        seed = rng.getrandbits(64)
        history: list[Shot] = []
        if index % 2:
            board = build_random_board(Random(seed))
            for _ in range(rng.randint(10, 16)):
                cell = choose_density_shot(tuple(history), rng)
                history.append((cell, *board.receive_shot(cell)))
        scenarios.append(Scenario(seed, tuple(history)))
    return tuple(scenarios)


def shots_remaining(strategy: Strategy, scenario: Scenario) -> int:
    return replay_shots(
        strategy, build_random_board(Random(scenario.fleet_seed)), scenario.history
    )


def train(
    layout_count: int, fleet_seed: int, ga_seed: int, population_size: int, generations: int
) -> dict:
    if layout_count < 2 or population_size < 4 or generations < 1:
        raise ValueError("Training needs at least two layouts, four chromosomes, and one generation.")
    rng = Random(ga_seed)
    scenarios = training_scenarios(layout_count, fleet_seed)

    @lru_cache(maxsize=None)
    def fitness(strategy: Strategy) -> float:
        return mean(shots_remaining(strategy, scenario) for scenario in scenarios)

    def random_strategy() -> Strategy:
        return Strategy(*(rng.randint(minimum, MAX_WEIGHT) for minimum in MIN_TRAINING_WEIGHTS))

    def rank(strategy: Strategy) -> tuple[float, tuple[int, ...]]:
        return fitness(strategy), astuple(strategy)

    population = [Strategy(16, 3, 12, 16, 0)]
    population.extend(random_strategy() for _ in range(population_size - 1))
    best_per_generation = []
    for generation in range(generations + 1):
        elite = min(population, key=rank)
        best_per_generation.append(fitness(elite))
        if generation == generations:
            break

        def parent() -> Strategy:
            return min(rng.choices(population, k=3), key=rank)

        offspring = [
            mutate(crossover(parent(), parent(), rng), rng)
            for _ in range(population_size - 2)
        ]
        population = [elite, random_strategy(), *offspring]

    return {
        "training_fleet_seed": fleet_seed,
        "ga_seed": ga_seed,
        "layouts": layout_count,
        "midgame_layouts": sum(bool(scenario.history) for scenario in scenarios),
        "population_size": population_size,
        "generations": generations,
        "minimum_weights": asdict(Strategy(*MIN_TRAINING_WEIGHTS)),
        "fitness": "mean additional shots to sink all ships",
        "best_per_generation": best_per_generation,
        "weights": asdict(elite),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layouts", type=int, default=128)
    parser.add_argument("--fleet-seed", type=int, default=4501)
    parser.add_argument("--ga-seed", type=int, default=4502)
    parser.add_argument("--population-size", type=int, default=20)
    parser.add_argument("--generations", type=int, default=14)
    parser.add_argument("--output", type=Path, default=STRATEGY_PATH)
    args = parser.parse_args()
    try:
        report = train(args.layouts, args.fleet_seed, args.ga_seed, args.population_size, args.generations)
    except ValueError as error:
        parser.error(str(error))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
