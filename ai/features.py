"""Normalized 8-feature per-cell representation for the Genetic Algorithm policy."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from ai.belief_state import Cell, Shot, _placements_by_length
from ai.density_policy import _sunk_cells_and_remaining
from config import BOARD_SIZE, FLEET

FEATURE_NAMES: tuple[str, ...] = (
    "density",
    "hit_density",
    "adjacent_hit",
    "line_extension",
    "parity",
    "edge_distance",
    "open_neighbors",
    "human_prior",
)
NUM_FEATURES = len(FEATURE_NAMES)
DEFAULT_HUMAN_PRIOR = 0.5

_PLACEMENTS_BY_LENGTH = _placements_by_length(BOARD_SIZE, tuple(set(FLEET)))
_HALF_SPAN = (BOARD_SIZE - 1) / 2.0
_DIRECTIONS: tuple[tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
_ALL_CELLS: tuple[Cell, ...] = tuple(
    (row, col) for row in range(BOARD_SIZE) for col in range(BOARD_SIZE)
)
_NEIGHBORS: dict[Cell, tuple[Cell, ...]] = {
    (row, col): tuple(
        (row + dr, col + dc)
        for dr, dc in _DIRECTIONS
        if 0 <= row + dr < BOARD_SIZE and 0 <= col + dc < BOARD_SIZE
    )
    for row, col in _ALL_CELLS
}
_EDGE_DISTANCES: dict[Cell, float] = {
    (row, col): (
        min(row, col, BOARD_SIZE - 1 - row, BOARD_SIZE - 1 - col) / _HALF_SPAN
        if _HALF_SPAN > 0
        else 0.0
    )
    for row, col in _ALL_CELLS
}


def heatmap_to_human_prior(
    heatmap: Sequence[Sequence[int | float]],
    games: int,
    *,
    alpha: float = 1.0,
) -> tuple[tuple[float, ...], ...]:
    """Convert a 10x10 placement count heatmap into a Laplace-smoothed prior grid."""
    if alpha <= 0:
        raise ValueError("Smoothing parameter alpha must be positive.")
    if games < 0:
        raise ValueError("Game count must be non-negative.")
    if len(heatmap) != BOARD_SIZE or any(len(row) != BOARD_SIZE for row in heatmap):
        raise ValueError(f"Heatmap must be {BOARD_SIZE}x{BOARD_SIZE}.")

    denom = games + 2.0 * alpha
    return tuple(
        tuple(
            min(1.0, max(0.0, (float(heatmap[row][col]) + alpha) / denom))
            for col in range(BOARD_SIZE)
        )
        for row in range(BOARD_SIZE)
    )


def smooth_human_prior(
    archive: Iterable[Iterable[Iterable[Cell]]],
    alpha: float = 1.0,
) -> tuple[tuple[float, ...], ...]:
    """Compute a Laplace-smoothed 10x10 human placement prior from archived layouts.

    Each item in ``archive`` is a layout (collection of ships, where each ship is
    a collection of ``(row, col)`` cells). Returns a 10x10 grid with values in
    ``[0.0, 1.0]``; an empty archive yields the uniform default ``0.5``.
    """
    if alpha <= 0:
        raise ValueError("Smoothing parameter alpha must be positive.")

    counts = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
    games = 0
    for layout in archive:
        games += 1
        seen: set[Cell] = set()
        for ship in layout:
            for cell in ship:
                row, col = int(cell[0]), int(cell[1])
                if 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE and (row, col) not in seen:
                    counts[row][col] += 1
                    seen.add((row, col))

    if games == 0:
        return tuple(
            tuple(DEFAULT_HUMAN_PRIOR for _ in range(BOARD_SIZE))
            for _ in range(BOARD_SIZE)
        )
    return heatmap_to_human_prior(counts, games, alpha=alpha)


def _classify_history(
    shot_history: Iterable[Shot],
) -> tuple[tuple[Shot, ...], set[Cell], set[Cell], set[Cell], set[Cell], list[int]]:
    history = tuple(shot_history)
    tried = {cell for cell, _, _ in history}
    misses = {cell for cell, outcome, _ in history if outcome == "miss"}
    non_miss = {cell for cell, outcome, _ in history if outcome != "miss"}
    resolved, remaining = _sunk_cells_and_remaining(history)
    unresolved_hits = non_miss - resolved
    return history, tried, misses, resolved, unresolved_hits, remaining


def is_target_mode(shot_history: Iterable[Shot]) -> bool:
    """Return True iff at least one hit cell is not yet resolved to a sunk ship."""
    _, _, _, _, unresolved_hits, _ = _classify_history(shot_history)
    return bool(unresolved_hits)


def compute_cell_features(
    shot_history: Iterable[Shot],
    human_prior: Sequence[Sequence[float]] | None = None,
) -> tuple[bool, dict[Cell, tuple[float, ...]]]:
    """Compute normalized 8-element feature vectors for every untried cell.

    Returns ``(target_mode, features_by_cell)`` where ``features_by_cell`` maps
    each untried ``(row, col)`` in row-major order to a tuple matching
    ``FEATURE_NAMES``.
    """
    if human_prior is not None:
        if len(human_prior) != BOARD_SIZE or any(len(r) != BOARD_SIZE for r in human_prior):
            raise ValueError(f"human_prior must be a {BOARD_SIZE}x{BOARD_SIZE} grid.")

    _, tried, misses, resolved, unresolved_hits, remaining = _classify_history(shot_history)
    target_mode = bool(unresolved_hits)
    blocked = misses | resolved

    density_counts: dict[Cell, int] = {}
    hit_density_counts: dict[Cell, int] = {}

    # Count multiplicity of each remaining ship length so duplicate lengths
    # (e.g., two length-3 ships) are only scanned once.
    length_counts: dict[int, int] = {}
    for length in remaining:
        length_counts[length] = length_counts.get(length, 0) + 1

    for length, multiplicity in length_counts.items():
        for placement in _PLACEMENTS_BY_LENGTH[length]:
            if not placement.isdisjoint(blocked):
                continue
            covers_hit = target_mode and not placement.isdisjoint(unresolved_hits)
            for cell in placement:
                if cell in tried:
                    continue
                density_counts[cell] = density_counts.get(cell, 0) + multiplicity
                if covers_hit:
                    hit_density_counts[cell] = hit_density_counts.get(cell, 0) + multiplicity

    max_density = max(density_counts.values(), default=0)
    max_hit_density = max(hit_density_counts.values(), default=0)

    # Precompute adjacent_hit and line_extension sets from unresolved_hits only.
    adjacent_cells: set[Cell] = set()
    line_extension_cells: set[Cell] = set()
    if unresolved_hits:
        for hr, hc in unresolved_hits:
            for dr, dc in _DIRECTIONS:
                nr, nc = hr + dr, hc + dc
                if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                    adjacent_cells.add((nr, nc))
                    # If the opposite cell is also an unresolved hit, (nr, nc)
                    # immediately extends a contiguous straight run of >= 2 hits.
                    if (hr - dr, hc - dc) in unresolved_hits:
                        line_extension_cells.add((nr, nc))

    parity_mod = min(remaining) if remaining else 2

    features: dict[Cell, tuple[float, ...]] = {}
    for cell in _ALL_CELLS:
        if cell in tried:
            continue
        row, col = cell
        density = density_counts.get(cell, 0) / max_density if max_density > 0 else 0.0
        hit_density = (
            hit_density_counts.get(cell, 0) / max_hit_density
            if max_hit_density > 0
            else 0.0
        )
        adjacent_hit = 1.0 if cell in adjacent_cells else 0.0
        line_extension = 1.0 if cell in line_extension_cells else 0.0
        parity = 1.0 if (row + col) % parity_mod == 0 else 0.0
        edge_distance = _EDGE_DISTANCES[cell]

        neighbors = _NEIGHBORS[cell]
        open_count = sum(1 for nb in neighbors if nb not in tried)
        open_neighbors = open_count / len(neighbors)

        if human_prior is None:
            prior = DEFAULT_HUMAN_PRIOR
        else:
            prior = min(1.0, max(0.0, float(human_prior[row][col])))

        features[cell] = (
            density,
            hit_density,
            adjacent_hit,
            line_extension,
            parity,
            edge_distance,
            open_neighbors,
            prior,
        )

    return target_mode, features