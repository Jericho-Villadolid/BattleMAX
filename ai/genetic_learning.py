"""Persist completed player replays and evolve the targeting strategy locally."""

from contextlib import closing
from dataclasses import asdict, dataclass
from functools import lru_cache
import json
import logging
from pathlib import Path
from random import Random
import sqlite3

from ai.belief_state import Shot
from ai.genetic_evolution import crossover, mutate, replay_shots
from ai.genetic_policy import GeneticPolicy, Strategy, load_strategy
from game.board import Board
from game.engine import Match
from game.placement import build_random_board
from game.user_paths import config_directory


REPLAY_LIMIT = 12
LEARNING_REPLAYS = 6
ANCHOR_SEEDS = (4701, 4702)
LOGGER = logging.getLogger(__name__)
STORAGE_ERRORS = (OSError, sqlite3.Error, ValueError, TypeError, KeyError)


@dataclass(frozen=True)
class Replay:
    placements: tuple[tuple[int, int, str], ...]
    shots: tuple[Shot, ...]

    def board(self) -> Board:
        board = Board()
        for row, col, direction in self.placements:
            if not board.place_ship((row, col), direction):
                raise ValueError("Invalid fleet in Genetic Algorithm replay.")
        if not board.fleet_ready:
            raise ValueError("Incomplete fleet in Genetic Algorithm replay.")
        return board

    @classmethod
    def from_match(cls, match: Match) -> "Replay":
        placements = tuple(
            (*ship[0], "H" if ship[0][0] == ship[-1][0] else "V")
            for ship in match.completed_fleet(0)
        )
        return cls(placements, match.shot_history(1))

    @classmethod
    def from_storage(cls, placements: str, shots: str) -> "Replay":
        return cls(
            tuple((row, col, direction) for row, col, direction in json.loads(placements)),
            tuple((tuple(cell), outcome, length) for cell, outcome, length in json.loads(shots)),
        )


def improve_strategy(incumbent: Strategy, replays: tuple[Replay, ...], seed: int) -> Strategy:
    """Run two small generations and keep only improvements on the replay batch."""
    rng = Random(seed)

    @lru_cache(maxsize=None)
    def player_cost(strategy: Strategy) -> int:
        total = 0
        for replay in replays:
            total += replay_shots(strategy, replay.board())
            if len(replay.shots) >= 2:
                prefix = replay.shots[:len(replay.shots) // 2]
                total += replay_shots(strategy, replay.board(), prefix)
        return total

    def anchor_cost(strategy: Strategy) -> int:
        return sum(
            replay_shots(strategy, build_random_board(Random(seed)))
            for seed in ANCHOR_SEEDS
        )

    population = [incumbent, load_strategy()]
    population.extend(mutate(incumbent, rng) for _ in range(4))
    candidates = list(population)
    for _ in range(2):
        ordered = sorted(population, key=player_cost)
        parents = ordered[:3]
        population = [*parents, *(
            mutate(crossover(rng.choice(parents), rng.choice(parents), rng), rng)
            for _ in range(3)
        )]
        candidates.extend(population)

    original_cost = player_cost(incumbent)
    anchor_limit = anchor_cost(incumbent)
    for candidate in sorted(dict.fromkeys(candidates), key=player_cost):
        if player_cost(candidate) >= original_cost:
            break
        if anchor_cost(candidate) <= anchor_limit:
            return candidate
    return incumbent


class GeneticLearning:
    """Share local learning state between the desktop and terminal games."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else config_directory() / "genetic-learning.sqlite3"

    def policy(self) -> GeneticPolicy:
        try:
            if self.path.exists():
                with closing(sqlite3.connect(self.path)) as database:
                    row = database.execute(
                        "SELECT weights FROM matches ORDER BY id DESC LIMIT 1"
                    ).fetchone()
                    if row is not None:
                        return GeneticPolicy(Strategy(**json.loads(row[0])))
        except STORAGE_ERRORS as error:
            LOGGER.warning("Could not load Genetic Algorithm match learning: %s", error)
        return GeneticPolicy()

    def record_match(self, match: Match) -> None:
        # Snapshotting rejects unfinished matches, before reading the fleet.
        replay = Replay.from_match(match)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path, timeout=15)) as database, database:
                database.execute("BEGIN IMMEDIATE")
                database.execute("""
                    CREATE TABLE IF NOT EXISTS matches (
                        id INTEGER PRIMARY KEY,
                        fleet TEXT NOT NULL,
                        shots TEXT NOT NULL,
                        winner INTEGER NOT NULL,
                        weights TEXT NOT NULL
                    )
                """)
                rows = database.execute(
                    "SELECT id, fleet, shots, weights FROM matches ORDER BY id DESC LIMIT ?",
                    (LEARNING_REPLAYS - 1,),
                ).fetchall()
                if rows:
                    last_id, _, _, weights = rows[0]
                    incumbent = Strategy(**json.loads(weights))
                else:
                    last_id = 0
                    incumbent = load_strategy()

                recent = (replay, *(Replay.from_storage(row[1], row[2]) for row in rows))
                learned = improve_strategy(incumbent, recent, last_id + 1)
                database.execute(
                    "INSERT INTO matches (fleet, shots, winner, weights) VALUES (?, ?, ?, ?)",
                    (
                        json.dumps(replay.placements),
                        json.dumps(replay.shots),
                        match.winner,
                        json.dumps(asdict(learned)),
                    ),
                )
                database.execute("DELETE FROM matches WHERE id <= ?", (last_id + 1 - REPLAY_LIMIT,))
        except STORAGE_ERRORS as error:
            LOGGER.warning("Could not save Genetic Algorithm match learning: %s", error)
