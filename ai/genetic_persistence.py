"""Atomic JSON persistence for Genetic Algorithm online state and human priors."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
import json
import logging
from pathlib import Path
from tempfile import NamedTemporaryFile
import threading

from ai.belief_state import Cell, Layout
from ai.evolution import evolve_online_budget, to_layout
from ai.features import heatmap_to_human_prior, smooth_human_prior
from ai.genetic_policy import Chromosome, GeneticPolicy, load_default_champion
from config import BOARD_SIZE, FLEET
from game.engine import Match
from game.user_paths import genetic_state_path

LOGGER = logging.getLogger(__name__)
MAX_ARCHIVE_SIZE = 100
DEFAULT_SEEDS = {"evolution_seed": 4901, "update_count": 0}


def _empty_heatmap() -> list[list[int]]:
    return [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]


def _serialize_layout(layout: Layout) -> list[list[list[int]]]:
    return [
        [[int(r), int(c)] for r, c in sorted(ship)]
        for ship in layout
    ]


def _deserialize_layout(raw: object) -> Layout:
    if not isinstance(raw, list) or len(raw) != len(FLEET):
        raise ValueError("Invalid layout length in archive.")
    ships: list[frozenset[Cell]] = []
    for ship in raw:
        if not isinstance(ship, list) or not ship:
            raise ValueError("Invalid ship in archived layout.")
        cells = frozenset((int(cell[0]), int(cell[1])) for cell in ship)
        for r, c in cells:
            if not (0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE):
                raise ValueError("Archived ship cell out of bounds.")
        ships.append(cells)
    return tuple(ships)


def _validate_heatmap(raw: object) -> list[list[int]]:
    if not isinstance(raw, list) or len(raw) != BOARD_SIZE:
        raise ValueError("Invalid heatmap rows.")
    grid: list[list[int]] = []
    for row in raw:
        if not isinstance(row, list) or len(row) != BOARD_SIZE:
            raise ValueError("Invalid heatmap columns.")
        grid.append([max(0, int(v)) for v in row])
    return grid


@dataclass
class GeneticState:
    champion: Chromosome
    population: list[Chromosome] = field(default_factory=list)
    layout_archive: list[Layout] = field(default_factory=list)
    placement_heatmap: list[list[int]] = field(default_factory=_empty_heatmap)
    games_observed: int = 0
    prequential_log: list[dict] = field(default_factory=list)
    seeds: dict[str, int] = field(default_factory=lambda: dict(DEFAULT_SEEDS))

    def human_prior(self, alpha: float = 1.0) -> tuple[tuple[float, ...], ...]:
        if self.games_observed > 0:
            return heatmap_to_human_prior(
                self.placement_heatmap, self.games_observed, alpha=alpha
            )
        return smooth_human_prior(self.layout_archive, alpha=alpha)

    def add_layout(self, layout: Layout | Iterable[Iterable[Cell]]) -> None:
        normalized = to_layout(layout)
        self.layout_archive.append(normalized)
        if len(self.layout_archive) > MAX_ARCHIVE_SIZE:
            self.layout_archive = self.layout_archive[-MAX_ARCHIVE_SIZE:]
        self.games_observed += 1
        seen: set[Cell] = set()
        for ship in normalized:
            for r, c in ship:
                if 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE and (r, c) not in seen:
                    self.placement_heatmap[r][c] += 1
                    seen.add((r, c))

    def to_dict(self) -> dict:
        return {
            "version": 2,
            "champion": self.champion.to_dict(),
            "population": [c.to_dict() for c in self.population],
            "layout_archive": [_serialize_layout(lay) for lay in self.layout_archive],
            "placement_heatmap": [list(row) for row in self.placement_heatmap],
            "games_observed": self.games_observed,
            "prequential_log": list(self.prequential_log),
            "seeds": dict(self.seeds),
        }

    @classmethod
    def default(cls) -> GeneticState:
        champion = load_default_champion()
        return cls(
            champion=champion,
            population=[champion],
            layout_archive=[],
            placement_heatmap=_empty_heatmap(),
            games_observed=0,
            prequential_log=[],
            seeds=dict(DEFAULT_SEEDS),
        )

    @classmethod
    def from_dict(cls, data: dict) -> GeneticState:
        if not isinstance(data, dict):
            raise ValueError("Genetic state root must be a JSON object.")
        champion = Chromosome.from_dict(data["champion"], normalize=True)
        raw_pop = data.get("population", [])
        if not isinstance(raw_pop, list):
            raise ValueError("population must be a list.")
        population = [Chromosome.from_dict(item, normalize=True) for item in raw_pop]
        if not population:
            population = [champion]

        raw_archive = data.get("layout_archive", [])
        if not isinstance(raw_archive, list):
            raise ValueError("layout_archive must be a list.")
        archive = [_deserialize_layout(item) for item in raw_archive][-MAX_ARCHIVE_SIZE:]

        heatmap = _validate_heatmap(data.get("placement_heatmap", _empty_heatmap()))
        games_observed = max(0, int(data.get("games_observed", len(archive))))

        raw_log = data.get("prequential_log", [])
        if not isinstance(raw_log, list):
            raise ValueError("prequential_log must be a list.")
        prequential_log = [dict(entry) for entry in raw_log if isinstance(entry, dict)]

        raw_seeds = data.get("seeds", DEFAULT_SEEDS)
        if not isinstance(raw_seeds, dict):
            raise ValueError("seeds must be a dict.")
        seeds = {str(k): int(v) for k, v in raw_seeds.items()}
        for k, v in DEFAULT_SEEDS.items():
            seeds.setdefault(k, v)

        return cls(
            champion=champion,
            population=population,
            layout_archive=archive,
            placement_heatmap=heatmap,
            games_observed=games_observed,
            prequential_log=prequential_log,
            seeds=seeds,
        )


def load_genetic_state(path: Path | None = None) -> GeneticState:
    """Load persisted GeneticState, falling back safely to the shipped champion."""
    target = genetic_state_path() if path is None else path
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        return GeneticState.from_dict(raw)
    except FileNotFoundError:
        return GeneticState.default()
    except (OSError, ValueError, KeyError, TypeError) as error:
        LOGGER.warning("Could not load genetic state from %s (%s); using default champion.", target, error)
        return GeneticState.default()


def save_genetic_state(state: GeneticState, path: Path | None = None) -> Path:
    """Atomically write GeneticState JSON using NamedTemporaryFile + Path.replace."""
    target = genetic_state_path() if path is None else path
    temporary_path: Path | None = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent, delete=False
        ) as output:
            temporary_path = Path(output.name)
            json.dump(state.to_dict(), output, indent=2)
            output.write("\n")
        temporary_path.replace(target)
        return target
    except OSError as error:
        LOGGER.warning("Could not save genetic state to %s: %s", target, error)
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise


class GeneticStateStore:
    """Thread-safe coordinator for loading policies and running online updates."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        evolve_every_n_games: int = 1,
    ) -> None:
        if evolve_every_n_games < 1:
            raise ValueError("evolve_every_n_games must be positive.")
        self.path = genetic_state_path() if path is None else path
        self.evolve_every_n_games = evolve_every_n_games
        self._lock = threading.Lock()

    def load_state(self) -> GeneticState:
        with self._lock:
            return load_genetic_state(self.path)

    def make_policy(self) -> GeneticPolicy:
        state = self.load_state()
        prior = state.human_prior() if state.games_observed > 0 else None
        return GeneticPolicy(state.champion, human_prior=prior)

    def record_match_and_evolve(
        self,
        match: Match,
        *,
        time_budget_seconds: float = 20.0,
        max_generations: int = 5,
        population_size: int = 12,
        batch_size: int = 16,
        random_val_size: int = 20,
        evolve: bool = True,
    ) -> dict:
        """Archive the human fleet, log prequential accuracy, and run online GA."""
        # Validate completed match before touching disk or lock.
        human_fleet = match.completed_fleet(0)
        ai_shots = match.shot_history(1)
        winner = match.winner

        shots_count = len(ai_shots)
        hits_count = sum(1 for _, outcome, _ in ai_shots if outcome != "miss")
        accuracy = hits_count / shots_count if shots_count > 0 else 0.0

        with self._lock:
            state = load_genetic_state(self.path)
            state.add_layout(human_fleet)
            update_index = state.seeds.get("update_count", 0) + 1
            state.seeds["update_count"] = update_index
            seed = state.seeds.get("evolution_seed", DEFAULT_SEEDS["evolution_seed"]) + update_index

            promoted = False
            evo_result: dict = {"promoted": False, "generations_run": 0}
            if evolve and state.games_observed % self.evolve_every_n_games == 0:
                prior = state.human_prior()
                evo_result = evolve_online_budget(
                    state.champion,
                    state.population,
                    state.layout_archive,
                    seed=seed,
                    time_budget_seconds=time_budget_seconds,
                    max_generations=max_generations,
                    population_size=population_size,
                    batch_size=batch_size,
                    random_val_size=random_val_size,
                    human_prior=prior,
                )
                promoted = bool(evo_result["promoted"])
                state.champion = evo_result["champion"]
                state.population = list(evo_result["population"])

            state.prequential_log.append({
                "game": state.games_observed,
                "shots": shots_count,
                "hits": hits_count,
                "accuracy": accuracy,
                "winner": winner,
                "promoted": promoted,
            })
            save_genetic_state(state, self.path)

        return {
            "promoted": promoted,
            "champion": state.champion,
            "games_observed": state.games_observed,
            "prequential_accuracy": accuracy,
            "evolution": evo_result,
        }