"""Evolutionary training, evaluation, and online promotion logic for GeneticPolicy."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from random import Random
from statistics import mean
from time import monotonic

from ai.belief_state import Cell, Layout, Shot, predict_feedback
from ai.features import is_target_mode
from ai.genetic_policy import CHROMOSOME_LENGTH, Chromosome, GeneticPolicy
from config import FLEET
from game.board import Board
from game.placement import build_random_board

FLEET_CELLS = sum(FLEET)


@dataclass(frozen=True)
class GAConfig:
    population_size: int = 36
    generations: int = 80
    layouts_per_generation: int = 50
    validation_layouts: int = 50
    champion_eval_layouts: int = 200
    tournament_k: int = 3
    elitism: int = 2
    blx_alpha: float = 0.3
    mutation_prob: float = 0.2
    mutation_sigma_start: float = 0.1
    mutation_sigma_end: float = 0.02
    early_stopping_patience: int = 15
    top_k_finalists: int = 5

    def __post_init__(self) -> None:
        if self.population_size < 2:
            raise ValueError("population_size must be at least 2.")
        if self.generations < 1:
            raise ValueError("generations must be at least 1.")
        if self.layouts_per_generation < 1:
            raise ValueError("layouts_per_generation must be at least 1.")
        if self.tournament_k < 1:
            raise ValueError("tournament_k must be at least 1.")
        if not 0 <= self.elitism < self.population_size:
            raise ValueError("elitism must be in [0, population_size).")
        if self.blx_alpha < 0.0:
            raise ValueError("blx_alpha must be non-negative.")
        if not 0.0 <= self.mutation_prob <= 1.0:
            raise ValueError("mutation_prob must be in [0, 1].")
        if self.mutation_sigma_start < 0.0 or self.mutation_sigma_end < 0.0:
            raise ValueError("mutation sigmas must be non-negative.")


def to_layout(source: Layout | Board | Iterable[Iterable[Cell]]) -> Layout:
    """Normalize a Board or nested ship cell iterable into a canonical Layout tuple."""
    if isinstance(source, Board):
        return tuple(frozenset(ship) for ship in source.ships)
    return tuple(frozenset((int(c[0]), int(c[1])) for c in ship) for ship in source)


def generate_random_layouts(count: int, rng: Random) -> list[Layout]:
    return [to_layout(build_random_board(rng)) for _ in range(count)]


def simulate_policy_on_layout(
    policy: Callable[[tuple[Shot, ...], Random], Cell],
    layout: Layout | Board,
    targeting_seed: int,
) -> dict:
    """Play a complete single-sided game against ``layout`` and record diagnostics."""
    ships = to_layout(layout)
    total_ship_cells = sum(len(ship) for ship in ships)
    targeting_rng = Random(targeting_seed)
    history: list[Shot] = []
    tried: set[Cell] = set()
    hits_landed = 0

    hunt_shots = 0
    hunt_hits = 0
    target_shots = 0
    target_hits = 0

    while hits_landed < total_ship_cells:
        observed = tuple(history)
        in_target = is_target_mode(observed)
        cell = policy(observed, targeting_rng)
        if cell in tried:
            raise ValueError(f"Policy repeated already-tried cell {cell}.")
        outcome, sunk_length = predict_feedback(ships, cell, tried)
        tried.add(cell)
        history.append((cell, outcome, sunk_length))

        is_hit = outcome != "miss"
        if is_hit:
            hits_landed += 1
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
        "accuracy": total_ship_cells / shots_to_sink,
        "hunt_shots": hunt_shots,
        "hunt_hits": hunt_hits,
        "target_shots": target_shots,
        "target_hits": target_hits,
    }


def evaluate_policy_on_layouts(
    chromosome: Chromosome,
    layouts: Sequence[Layout | Board],
    targeting_seeds: Sequence[int],
    *,
    human_prior: Sequence[Sequence[float]] | None = None,
) -> dict:
    """Evaluate a chromosome across a shared batch of layouts and targeting seeds."""
    if not layouts:
        raise ValueError("At least one layout is required for evaluation.")
    if len(layouts) != len(targeting_seeds):
        raise ValueError("layouts and targeting_seeds must have the same length.")

    policy = GeneticPolicy(chromosome, human_prior=human_prior)
    shots_list: list[int] = []
    accuracies: list[float] = []
    hunt_shots = 0
    hunt_hits = 0
    target_shots = 0
    target_hits = 0

    for layout, seed in zip(layouts, targeting_seeds, strict=True):
        res = simulate_policy_on_layout(policy, layout, seed)
        shots_list.append(res["shots_to_sink"])
        accuracies.append(res["accuracy"])
        hunt_shots += res["hunt_shots"]
        hunt_hits += res["hunt_hits"]
        target_shots += res["target_shots"]
        target_hits += res["target_hits"]

    return {
        "fitness": mean(accuracies),
        "mean_accuracy": mean(accuracies),
        "mean_shots": mean(shots_list),
        "hunt_hit_rate": hunt_hits / hunt_shots if hunt_shots else 0.0,
        "target_hit_rate": target_hits / target_shots if target_shots else 0.0,
        "hunt_shots": hunt_shots,
        "hunt_hits": hunt_hits,
        "target_shots": target_shots,
        "target_hits": target_hits,
        "shots": shots_list,
        "accuracies": accuracies,
    }


def tournament_select(
    scored_population: Sequence[tuple[Chromosome, float]],
    k: int,
    rng: Random,
) -> Chromosome:
    """Select the highest-fitness chromosome from a random k-way tournament."""
    if not scored_population:
        raise ValueError("scored_population must not be empty.")
    sample_size = min(k, len(scored_population))
    contenders = rng.sample(list(scored_population), sample_size)
    return max(contenders, key=lambda pair: pair[1])[0]


def blx_alpha_crossover(
    parent_a: Chromosome,
    parent_b: Chromosome,
    rng: Random,
    alpha: float = 0.3,
) -> Chromosome:
    """Blend crossover (BLX-alpha), clamped to [-1, 1] and L2-normalized per mode."""
    vec_a = parent_a.to_vector()
    vec_b = parent_b.to_vector()
    child: list[float] = []
    for a, b in zip(vec_a, vec_b, strict=True):
        lo = min(a, b)
        hi = max(a, b)
        span = hi - lo
        gene = rng.uniform(lo - alpha * span, hi + alpha * span)
        child.append(min(1.0, max(-1.0, gene)))
    return Chromosome.from_vector(child, normalize=True, clamp=True)


def gaussian_mutate(
    chromosome: Chromosome,
    rng: Random,
    *,
    prob: float = 0.2,
    sigma: float = 0.1,
) -> Chromosome:
    """Per-gene Gaussian mutation, clamped to [-1, 1] and L2-normalized per mode."""
    genes = list(chromosome.to_vector())
    for i in range(CHROMOSOME_LENGTH):
        if rng.random() < prob:
            genes[i] = min(1.0, max(-1.0, genes[i] + rng.gauss(0.0, sigma)))
    return Chromosome.from_vector(genes, normalize=True, clamp=True)


def select_champion(
    candidates: Sequence[Chromosome],
    layouts: Sequence[Layout | Board],
    targeting_seeds: Sequence[int],
    *,
    human_prior: Sequence[Sequence[float]] | None = None,
) -> tuple[Chromosome, dict]:
    """Re-evaluate candidate chromosomes on fresh layouts and return the best."""
    if not candidates:
        raise ValueError("At least one candidate is required.")
    unique_candidates = list(dict.fromkeys(candidates))
    best_chrom = unique_candidates[0]
    best_metrics = evaluate_policy_on_layouts(
        best_chrom, layouts, targeting_seeds, human_prior=human_prior
    )
    for chrom in unique_candidates[1:]:
        metrics = evaluate_policy_on_layouts(
            chrom, layouts, targeting_seeds, human_prior=human_prior
        )
        if metrics["mean_accuracy"] > best_metrics["mean_accuracy"]:
            best_chrom = chrom
            best_metrics = metrics
    return best_chrom, best_metrics


def _decay_sigma(config: GAConfig, generation: int) -> float:
    if config.generations <= 1:
        return config.mutation_sigma_start
    frac = min(1.0, max(0.0, generation / (config.generations - 1)))
    return config.mutation_sigma_start + frac * (
        config.mutation_sigma_end - config.mutation_sigma_start
    )


def evolve_offline(
    config: GAConfig,
    seed: int,
    *,
    human_prior: Sequence[Sequence[float]] | None = None,
    initial_population: Sequence[Chromosome] | None = None,
    progress_callback: Callable[[dict], None] | None = None,
) -> dict:
    """Run deterministic offline GA evolution with common random numbers and early stopping."""
    master_rng = Random(seed)
    ga_rng = Random(master_rng.getrandbits(64))
    layout_rng = Random(master_rng.getrandbits(64))
    val_rng = Random(master_rng.getrandbits(64))
    final_rng = Random(master_rng.getrandbits(64))

    if initial_population:
        population = [c.normalized() for c in initial_population[: config.population_size]]
        while len(population) < config.population_size:
            population.append(Chromosome.random(ga_rng))
    else:
        population = [Chromosome.random(ga_rng) for _ in range(config.population_size)]

    val_layouts = (
        generate_random_layouts(config.validation_layouts, val_rng)
        if config.validation_layouts > 0
        else []
    )
    val_seeds = [val_rng.getrandbits(64) for _ in range(len(val_layouts))]

    history: list[dict] = []
    best_val_accuracy = -1.0
    no_improve_count = 0
    hall_of_fame: list[tuple[Chromosome, float]] = []
    stopped_early = False

    for gen in range(config.generations):
        gen_layouts = generate_random_layouts(config.layouts_per_generation, layout_rng)
        gen_seeds = [layout_rng.getrandbits(64) for _ in range(config.layouts_per_generation)]

        evaluated: list[tuple[Chromosome, dict]] = [
            (
                chrom,
                evaluate_policy_on_layouts(
                    chrom, gen_layouts, gen_seeds, human_prior=human_prior
                ),
            )
            for chrom in population
        ]
        evaluated.sort(key=lambda pair: pair[1]["mean_accuracy"], reverse=True)

        best_chrom, best_metrics = evaluated[0]
        val_metrics = None
        if val_layouts:
            val_metrics = evaluate_policy_on_layouts(
                best_chrom, val_layouts, val_seeds, human_prior=human_prior
            )
            val_acc = val_metrics["mean_accuracy"]
            hall_of_fame.append((best_chrom, val_acc))
            if val_acc > best_val_accuracy + 1e-12:
                best_val_accuracy = val_acc
                no_improve_count = 0
            else:
                no_improve_count += 1
        else:
            hall_of_fame.append((best_chrom, best_metrics["mean_accuracy"]))

        gen_log = {
            "generation": gen + 1,
            "best_fitness": best_metrics["mean_accuracy"],
            "best_mean_shots": best_metrics["mean_shots"],
            "best_hunt_hit_rate": best_metrics["hunt_hit_rate"],
            "best_target_hit_rate": best_metrics["target_hit_rate"],
            "mean_population_fitness": mean(m["mean_accuracy"] for _, m in evaluated),
            "validation_fitness": val_metrics["mean_accuracy"] if val_metrics else None,
            "validation_mean_shots": val_metrics["mean_shots"] if val_metrics else None,
        }
        history.append(gen_log)
        if progress_callback is not None:
            progress_callback(gen_log)

        if val_layouts and config.early_stopping_patience > 0 and no_improve_count >= config.early_stopping_patience:
            stopped_early = True
            break

        sigma = _decay_sigma(config, gen)
        scored = [(c, m["mean_accuracy"]) for c, m in evaluated]
        next_population: list[Chromosome] = [c for c, _ in evaluated[: config.elitism]]
        while len(next_population) < config.population_size:
            parent_a = tournament_select(scored, config.tournament_k, ga_rng)
            parent_b = tournament_select(scored, config.tournament_k, ga_rng)
            child = blx_alpha_crossover(parent_a, parent_b, ga_rng, alpha=config.blx_alpha)
            child = gaussian_mutate(
                child, ga_rng, prob=config.mutation_prob, sigma=sigma
            )
            next_population.append(child)
        population = next_population

    # Re-evaluate top-K unique finalists on fresh layouts to choose final champion.
    hall_of_fame.sort(key=lambda pair: pair[1], reverse=True)
    finalists: list[Chromosome] = []
    for chrom, _ in hall_of_fame:
        if chrom not in finalists:
            finalists.append(chrom)
        if len(finalists) >= config.top_k_finalists:
            break
    for chrom in population:
        if len(finalists) >= config.top_k_finalists:
            break
        if chrom not in finalists:
            finalists.append(chrom)

    eval_count = max(1, config.champion_eval_layouts)
    final_layouts = generate_random_layouts(eval_count, final_rng)
    final_seeds = [final_rng.getrandbits(64) for _ in range(eval_count)]
    champion, champion_metrics = select_champion(
        finalists, final_layouts, final_seeds, human_prior=human_prior
    )

    return {
        "champion": champion,
        "champion_metrics": {
            "mean_accuracy": champion_metrics["mean_accuracy"],
            "mean_shots": champion_metrics["mean_shots"],
            "hunt_hit_rate": champion_metrics["hunt_hit_rate"],
            "target_hit_rate": champion_metrics["target_hit_rate"],
            "eval_layouts": eval_count,
        },
        "population": population,
        "history": history,
        "stopped_early": stopped_early,
        "generations_completed": len(history),
    }


def should_promote(
    incumbent: Chromosome,
    challenger: Chromosome,
    archived_val_layouts: Sequence[Layout | Board],
    random_val_layouts: Sequence[Layout | Board],
    seed: int,
    *,
    human_prior: Sequence[Sequence[float]] | None = None,
    max_random_shot_regression: float = 0.3,
) -> tuple[bool, dict]:
    """Promote challenger only if it strictly improves archived validation accuracy
    AND regresses by at most ``max_random_shot_regression`` mean shots on random layouts.
    """
    if not archived_val_layouts or not random_val_layouts:
        return False, {"reason": "empty_validation_split"}

    rng = Random(seed)
    arch_seeds = [rng.getrandbits(64) for _ in range(len(archived_val_layouts))]
    rand_seeds = [rng.getrandbits(64) for _ in range(len(random_val_layouts))]

    inc_arch = evaluate_policy_on_layouts(
        incumbent, archived_val_layouts, arch_seeds, human_prior=human_prior
    )
    chal_arch = evaluate_policy_on_layouts(
        challenger, archived_val_layouts, arch_seeds, human_prior=human_prior
    )
    inc_rand = evaluate_policy_on_layouts(
        incumbent, random_val_layouts, rand_seeds, human_prior=human_prior
    )
    chal_rand = evaluate_policy_on_layouts(
        challenger, random_val_layouts, rand_seeds, human_prior=human_prior
    )

    arch_improved = chal_arch["mean_accuracy"] > inc_arch["mean_accuracy"] + 1e-12
    random_shot_delta = chal_rand["mean_shots"] - inc_rand["mean_shots"]
    random_ok = random_shot_delta <= max_random_shot_regression + 1e-12
    promote = bool(arch_improved and random_ok)

    return promote, {
        "incumbent_archived_accuracy": inc_arch["mean_accuracy"],
        "challenger_archived_accuracy": chal_arch["mean_accuracy"],
        "incumbent_random_shots": inc_rand["mean_shots"],
        "challenger_random_shots": chal_rand["mean_shots"],
        "random_shot_delta": random_shot_delta,
        "promoted": promote,
    }


def evolve_online_budget(
    incumbent: Chromosome,
    population: Sequence[Chromosome],
    archived_layouts: Sequence[Layout | Board],
    *,
    seed: int,
    time_budget_seconds: float = 20.0,
    max_generations: int = 5,
    population_size: int = 12,
    batch_size: int = 16,
    random_val_size: int = 20,
    human_prior: Sequence[Sequence[float]] | None = None,
    max_random_shot_regression: float = 0.3,
) -> dict:
    """Run a time-bounded online GA update on a 50/50 archived+random layout mix."""
    started = monotonic()
    normalized_archive = [to_layout(lay) for lay in archived_layouts]
    if not normalized_archive:
        return {
            "promoted": False,
            "champion": incumbent,
            "population": list(population) or [incumbent],
            "metrics": {"reason": "no_archived_layouts"},
            "generations_run": 0,
            "elapsed_seconds": monotonic() - started,
        }

    master_rng = Random(seed)
    ga_rng = Random(master_rng.getrandbits(64))
    layout_rng = Random(master_rng.getrandbits(64))
    val_rng = Random(master_rng.getrandbits(64))

    # Held-out split of archived human layouts (at least 1 layout in validation).
    if len(normalized_archive) >= 4:
        val_count = max(1, len(normalized_archive) // 4)
        shuffled_indices = list(range(len(normalized_archive)))
        val_rng.shuffle(shuffled_indices)
        val_idx = set(shuffled_indices[:val_count])
        train_archive = [
            lay for i, lay in enumerate(normalized_archive) if i not in val_idx
        ]
        val_archive = [
            lay for i, lay in enumerate(normalized_archive) if i in val_idx
        ]
    else:
        train_archive = list(normalized_archive)
        val_archive = list(normalized_archive)

    random_val_layouts = generate_random_layouts(random_val_size, val_rng)

    pop_size = max(4, population_size)
    pop: list[Chromosome] = [incumbent.normalized()]
    for chrom in population:
        normed = chrom.normalized()
        if normed not in pop:
            pop.append(normed)
        if len(pop) >= pop_size:
            break
    while len(pop) < pop_size:
        pop.append(gaussian_mutate(incumbent, ga_rng, prob=0.35, sigma=0.12))

    best_challenger = incumbent
    best_train_fitness = -1.0
    generations_run = 0
    # Reserve ~25% of the budget for final promotion validation if tight.
    evo_deadline = started + max(0.05, time_budget_seconds * 0.75)

    for gen in range(max_generations):
        if gen > 0 and monotonic() >= evo_deadline:
            break

        half = max(1, batch_size // 2)
        arch_batch = [layout_rng.choice(train_archive) for _ in range(half)]
        rand_batch = generate_random_layouts(batch_size - half, layout_rng)
        mixed_batch = arch_batch + rand_batch
        batch_seeds = [layout_rng.getrandbits(64) for _ in range(len(mixed_batch))]

        scored: list[tuple[Chromosome, float]] = []
        for chrom in pop:
            res = evaluate_policy_on_layouts(
                chrom, mixed_batch, batch_seeds, human_prior=human_prior
            )
            scored.append((chrom, res["mean_accuracy"]))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        if scored[0][1] > best_train_fitness:
            best_train_fitness = scored[0][1]
            best_challenger = scored[0][0]
        generations_run += 1

        if monotonic() >= evo_deadline:
            break

        elitism = min(2, len(scored))
        next_pop = [c for c, _ in scored[:elitism]]
        sigma = 0.1 * (1.0 - 0.5 * (gen / max(1, max_generations - 1)))
        while len(next_pop) < pop_size:
            pa = tournament_select(scored, min(3, len(scored)), ga_rng)
            pb = tournament_select(scored, min(3, len(scored)), ga_rng)
            child = blx_alpha_crossover(pa, pb, ga_rng, alpha=0.3)
            child = gaussian_mutate(child, ga_rng, prob=0.2, sigma=sigma)
            next_pop.append(child)
        pop = next_pop

    if best_challenger == incumbent:
        promoted = False
        gate_metrics = {"promoted": False, "reason": "challenger_equals_incumbent"}
    else:
        promoted, gate_metrics = should_promote(
            incumbent,
            best_challenger,
            val_archive,
            random_val_layouts,
            val_rng.getrandbits(64),
            human_prior=human_prior,
            max_random_shot_regression=max_random_shot_regression,
        )

    final_champion = best_challenger if promoted else incumbent
    return {
        "promoted": promoted,
        "champion": final_champion,
        "population": pop,
        "metrics": gate_metrics,
        "generations_run": generations_run,
        "elapsed_seconds": monotonic() - started,
    }


# Alias matching the specification naming
run_online_evolution = evolve_online_budget