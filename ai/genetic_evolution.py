"""Deprecated compatibility shim forwarding to ``ai.evolution``."""

from ai.evolution import (
    GAConfig,
    blx_alpha_crossover,
    blx_alpha_crossover as crossover,
    evaluate_policy_on_layouts,
    evolve_offline,
    evolve_online_budget,
    gaussian_mutate,
    gaussian_mutate as mutate,
    run_online_evolution,
    select_champion,
    should_promote,
    simulate_policy_on_layout,
    tournament_select,
)

__all__ = [
    "GAConfig",
    "blx_alpha_crossover",
    "crossover",
    "evaluate_policy_on_layouts",
    "evolve_offline",
    "evolve_online_budget",
    "gaussian_mutate",
    "mutate",
    "run_online_evolution",
    "select_champion",
    "should_promote",
    "simulate_policy_on_layout",
    "tournament_select",
]