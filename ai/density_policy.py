from collections import Counter
from random import Random

from ai.belief_state import Cell, Shot, placement_options
from ai.random_policy import choose_random_shot
from config import BOARD_SIZE, FLEET


def placement_density(shot_history: tuple[Shot, ...]) -> Counter[Cell]:
    """Count legal individual ship placements, favoring extensions of hits."""
    tried = {cell for cell, _, _ in shot_history}
    hits = {cell for cell, outcome, _ in shot_history if outcome != "miss"}
    remaining = Counter(FLEET)
    remaining.subtract(length for _, outcome, length in shot_history if outcome == "sunk")
    scores: Counter[Cell] = Counter()
    for length, ships in placement_options(BOARD_SIZE, FLEET, shot_history).items():
        for ship in ships:
            # Fully revealed placements explain past sinks, and have no targets.
            weight = max(0, remaining[length]) * (1 + BOARD_SIZE * len(ship & hits))
            for cell in ship - tried:
                scores[cell] += weight
    return +scores


def choose_density_shot(shot_history: tuple[Shot, ...], rng: Random) -> Cell:
    scores = placement_density(shot_history)
    if scores:
        return min(scores, key=lambda cell: (-scores[cell], cell))
    return choose_random_shot(shot_history, rng)
