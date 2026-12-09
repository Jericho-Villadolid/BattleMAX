"""Score untried cells with a strategy evolved in simulated matches."""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
from random import Random

from ai.belief_state import Cell, Shot, placement_options
from config import BOARD_SIZE, FLEET


STRATEGY_PATH = Path(__file__).with_name("genetic_strategy.json")
MAX_WEIGHT = 20
CELLS = tuple((row, col) for row in range(BOARD_SIZE) for col in range(BOARD_SIZE))


@dataclass(frozen=True)
class Strategy:
    hunt_arrangement: int
    hunt_checkerboard: int
    target_arrangement: int
    target_proximity: int
    target_checkerboard: int

    def __post_init__(self) -> None:
        for weight in vars(self).values():
            if type(weight) is not int or not 0 <= weight <= MAX_WEIGHT:
                raise ValueError(f"Strategy weights must be integers from 0 to {MAX_WEIGHT}.")


@lru_cache(maxsize=1)
def load_strategy() -> Strategy:
    report = json.loads(STRATEGY_PATH.read_text(encoding="utf-8"))
    return Strategy(**report["weights"])


@lru_cache(maxsize=1024)
def shot_features(history: tuple[Shot, ...]) -> tuple[bool, tuple[tuple[Cell, float, float, int], ...]]:
    """Return normalized arrangement, hit proximity, and checkerboard features."""
    tried = {cell for cell, _, _ in history}
    hits = {cell for cell, outcome, _ in history if outcome == "hit"}
    options = placement_options(BOARD_SIZE, FLEET, history)
    afloat = Counter(FLEET)
    confirmed_sunk: set[Cell] = set()
    for cell, outcome, length in history:
        if outcome == "sunk" and length is not None:
            afloat[length] -= 1
            candidates = [ship for ship in options.get(length, ()) if cell in ship]
            if candidates:
                confirmed_sunk.update(frozenset.intersection(*candidates))
    hits.difference_update(confirmed_sunk)

    arrangements: Counter[Cell] = Counter()
    active_hits: set[Cell] = set()
    for length, placements in options.items():
        if afloat[length] <= 0:
            continue
        for placement in placements:
            untried = placement - tried
            if untried and placement.isdisjoint(confirmed_sunk):
                active_hits.update(placement & hits)
                for cell in untried:
                    arrangements[cell] += afloat[length]

    scale = max(arrangements.values(), default=1)
    features = []
    for row, col in CELLS:
        cell = (row, col)
        if cell in tried:
            continue
        proximity = 0.0
        if active_hits:
            distance = min(abs(row - r) + abs(col - c) for r, c in active_hits)
            proximity = 1 / distance
        checkerboard = int((row + col) % 2 == 0)
        features.append((cell, arrangements[cell] / scale, proximity, checkerboard))
    return bool(active_hits), tuple(features)


class GeneticPolicy:
    """Apply the trained chromosome to the current match's observations."""

    def __init__(self, strategy: Strategy | None = None) -> None:
        self.strategy = strategy if strategy is not None else load_strategy()

    def __call__(self, shot_history: tuple[Shot, ...], rng: Random) -> Cell:
        targeting, candidates = shot_features(shot_history)
        if not candidates:
            raise ValueError("No untried cells remain.")

        if targeting:
            arrangement = self.strategy.target_arrangement
            proximity = self.strategy.target_proximity
            checkerboard = self.strategy.target_checkerboard
        else:
            arrangement = self.strategy.hunt_arrangement
            proximity = 0
            checkerboard = self.strategy.hunt_checkerboard

        def score(candidate: tuple[Cell, float, float, int]) -> float:
            _, density, distance, parity = candidate
            return arrangement * density + proximity * distance + checkerboard * parity

        # Features are in row-major order, which makes ties reproducible.
        return max(candidates, key=score)[0]
