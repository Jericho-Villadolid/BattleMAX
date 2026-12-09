from collections import Counter
from random import Random

from ai.belief_state import Cell, Shot, sample_layouts
from ai.fleet_sample import FleetSample


class GreedyPolicy(FleetSample):
    """Choose the cell with the highest sampled hit probability."""

    def __init__(self, *, sample_size: int = 128) -> None:
        if sample_size < 1:
            raise ValueError("Sample size must be positive.")
        super().__init__(sample_size)

    def __call__(self, shot_history: tuple[Shot, ...], rng: Random) -> Cell:
        self.update_sample(shot_history, rng, sample_layouts)
        tried = {cell for cell, _, _ in shot_history}
        counts = Counter(
            cell for layout in self._layouts for ship in layout for cell in ship - tried
        )
        if counts:
            return min(counts, key=lambda cell: (-counts[cell], cell))
        return self.fallback_shot(shot_history, rng)
