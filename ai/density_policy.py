"""A sampler-free baseline: count every legal placement of the remaining ships.

This is the standard probability-density approach to Battleship. It needs no
fleet sampling, so it is a useful yardstick for the sampled policies.
"""
from collections import Counter
from random import Random

from ai.belief_state import Cell, Shot, _placements_by_length
from ai.random_policy import choose_random_shot
from config import BOARD_SIZE, FLEET


def _lines_through(cell: Cell, length: int) -> list[frozenset[Cell]]:
    row, col = cell
    lines = []
    for offset in range(length):
        horizontal = [(row, col - offset + step) for step in range(length)]
        vertical = [(row - offset + step, col) for step in range(length)]
        for cells in (horizontal, vertical):
            if all(0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE for r, c in cells):
                lines.append(frozenset(cells))
    return lines


def _sunk_cells_and_remaining(history: tuple[Shot, ...]) -> tuple[set[Cell], list[int]]:
    """Infer which non-miss cells belong to sunk ships, and which ships remain."""
    non_miss = {cell for cell, outcome, _ in history if outcome != "miss"}
    resolved: set[Cell] = set()
    remaining = list(FLEET)

    for cell, outcome, length in history:
        if outcome != "sunk":
            continue
        if length in remaining:
            remaining.remove(length)
        candidates = [
            line
            for line in _lines_through(cell, length)
            if line <= non_miss and line.isdisjoint(resolved)
        ]
        if candidates:
            # Cells every candidate agrees on are certainly part of this ship.
            resolved |= set.intersection(*(set(line) for line in candidates))
    return resolved, remaining


def choose_density_shot(shot_history, rng: Random) -> Cell:
    history = tuple(shot_history)
    tried = {cell for cell, _, _ in history}
    misses = {cell for cell, outcome, _ in history if outcome == "miss"}
    resolved, remaining = _sunk_cells_and_remaining(history)
    open_hits = {
        cell for cell, outcome, _ in history if outcome != "miss"
    } - resolved

    placements = _placements_by_length(BOARD_SIZE, tuple(set(FLEET)))
    legal = [
        placement
        for length in remaining
        for placement in placements[length]
        if placement.isdisjoint(misses) and placement.isdisjoint(resolved)
    ]
    # Target mode: once a ship is hit, only placements that cover a hit matter.
    targeting = [placement for placement in legal if placement & open_hits]
    pool = targeting or legal

    scores = Counter(
        cell for placement in pool for cell in placement if cell not in tried
    )
    if not scores:
        return choose_random_shot(history, rng)
    best = max(scores.values())
    return rng.choice(sorted(cell for cell, count in scores.items() if count == best))
