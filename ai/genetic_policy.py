"""Two-mode linear scoring policy parameterized by a 16-float GA chromosome."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
from random import Random

from ai.belief_state import Cell, Shot
from ai.features import NUM_FEATURES, compute_cell_features

STRATEGY_PATH = Path(__file__).with_name("genetic_strategy.json")
CHROMOSOME_LENGTH = NUM_FEATURES * 2
TIE_TOLERANCE = 1e-12


def _normalize_mode(weights: Sequence[float]) -> tuple[float, ...]:
    norm = math.sqrt(sum(w * w for w in weights))
    if norm <= 0.0:
        return tuple(0.0 for _ in weights)
    return tuple(w / norm for w in weights)


def _validate_mode(weights: Sequence[float], label: str) -> tuple[float, ...]:
    values = tuple(float(w) for w in weights)
    if len(values) != NUM_FEATURES:
        raise ValueError(f"{label} must have exactly {NUM_FEATURES} weights.")
    for w in values:
        if not math.isfinite(w) or not (-1.0 <= w <= 1.0):
            raise ValueError(f"{label} weights must be finite floats in [-1.0, 1.0].")
    return values


@dataclass(frozen=True)
class Chromosome:
    """16-float chromosome split into hunt (8) and target (8) weight vectors."""

    hunt_weights: tuple[float, ...]
    target_weights: tuple[float, ...]

    def __post_init__(self) -> None:
        hunt = _validate_mode(self.hunt_weights, "hunt_weights")
        target = _validate_mode(self.target_weights, "target_weights")
        object.__setattr__(self, "hunt_weights", hunt)
        object.__setattr__(self, "target_weights", target)

    def normalized(self) -> Chromosome:
        """Return a copy with each 8-weight mode vector L2-normalized."""
        return Chromosome(
            hunt_weights=_normalize_mode(self.hunt_weights),
            target_weights=_normalize_mode(self.target_weights),
        )

    def to_vector(self) -> tuple[float, ...]:
        return self.hunt_weights + self.target_weights

    @classmethod
    def from_vector(
        cls,
        genes: Sequence[float],
        *,
        normalize: bool = True,
        clamp: bool = False,
    ) -> Chromosome:
        if len(genes) != CHROMOSOME_LENGTH:
            raise ValueError(f"Chromosome vector must have length {CHROMOSOME_LENGTH}.")
        vals = [float(g) for g in genes]
        if clamp:
            vals = [min(1.0, max(-1.0, g)) for g in vals]
        chrom = cls(
            hunt_weights=tuple(vals[:NUM_FEATURES]),
            target_weights=tuple(vals[NUM_FEATURES:]),
        )
        return chrom.normalized() if normalize else chrom

    @classmethod
    def random(cls, rng: Random) -> Chromosome:
        genes = [rng.uniform(-1.0, 1.0) for _ in range(CHROMOSOME_LENGTH)]
        return cls.from_vector(genes, normalize=True)

    def to_dict(self) -> dict[str, list[float]]:
        return {
            "hunt_weights": list(self.hunt_weights),
            "target_weights": list(self.target_weights),
        }

    @classmethod
    def from_dict(cls, data: dict, *, normalize: bool = False) -> Chromosome:
        if not isinstance(data, dict):
            raise ValueError("Chromosome JSON object must be a mapping.")
        chrom = cls(
            hunt_weights=tuple(data["hunt_weights"]),
            target_weights=tuple(data["target_weights"]),
        )
        return chrom.normalized() if normalize else chrom


FALLBACK_CHAMPION = Chromosome(
    # density, hit_density, adjacent_hit, line_extension, parity, edge_distance, open_neighbors, human_prior
    hunt_weights=(0.88, 0.0, 0.0, 0.0, 0.35, 0.18, 0.12, 0.24),
    target_weights=(0.20, 0.85, 0.25, 0.40, 0.0, 0.05, 0.05, 0.08),
).normalized()


@lru_cache(maxsize=4)
def _load_champion_cached(path_str: str) -> Chromosome:
    path = Path(path_str)
    report = json.loads(path.read_text(encoding="utf-8"))
    if "champion" in report and isinstance(report["champion"], dict):
        return Chromosome.from_dict(report["champion"], normalize=True)
    return Chromosome.from_dict(report, normalize=True)


def load_default_champion(path: Path | None = None) -> Chromosome:
    """Load the shipped pre-trained champion from ``ai/genetic_strategy.json``."""
    target_path = STRATEGY_PATH if path is None else path
    try:
        return _load_champion_cached(str(target_path.resolve()))
    except (OSError, ValueError, KeyError, TypeError):
        return FALLBACK_CHAMPION


class GeneticPolicy:
    """Stateless linear targeting policy using a 16-float chromosome.

    Reads only ``shot_history`` (and optional ``human_prior``); never inspects any
    board or true ship layout.
    """

    def __init__(
        self,
        chromosome: Chromosome | None = None,
        human_prior: Sequence[Sequence[float]] | None = None,
    ) -> None:
        self.chromosome = (
            chromosome if chromosome is not None else load_default_champion()
        )
        self.human_prior = human_prior

    def __call__(self, shot_history: Iterable[Shot], rng: Random) -> Cell:
        target_mode, cell_features = compute_cell_features(
            shot_history, human_prior=self.human_prior
        )
        if not cell_features:
            raise ValueError("No untried cells remain.")

        weights = (
            self.chromosome.target_weights
            if target_mode
            else self.chromosome.hunt_weights
        )
        w0, w1, w2, w3, w4, w5, w6, w7 = weights

        best_score = -math.inf
        best_cells: list[Cell] = []
        for cell, f in cell_features.items():
            score = (
                w0 * f[0]
                + w1 * f[1]
                + w2 * f[2]
                + w3 * f[3]
                + w4 * f[4]
                + w5 * f[5]
                + w6 * f[6]
                + w7 * f[7]
            )
            if score > best_score + TIE_TOLERANCE:
                best_score = score
                best_cells = [cell]
            elif score >= best_score - TIE_TOLERANCE:
                best_cells.append(cell)

        return rng.choice(best_cells)