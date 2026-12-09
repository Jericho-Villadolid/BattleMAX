from random import Random

from ai.belief_state import Cell, Layout, Shot, compatible_layouts
from ai.density_policy import placement_density
from ai.random_policy import choose_random_shot
from config import BOARD_SIZE, FLEET


class FleetSample:
    """Maintain a bounded fleet sample and expose decision diagnostics."""

    def __init__(self, sample_size: int) -> None:
        self.sample_size = sample_size
        self._layouts: tuple[Layout, ...] = ()
        self._history: tuple[Shot, ...] = ()
        self.last_sample_size = 0
        self.last_distinct_layouts = 0
        self.last_fallback: str | None = None

    def update_sample(self, history: tuple[Shot, ...], rng: Random, sampler) -> None:
        self.retain_compatible(history)
        missing = self.sample_size - len(self._layouts)
        if missing:
            self._layouts += tuple(sampler(BOARD_SIZE, FLEET, history, rng, sample_size=missing))

        self.record_sample()

    def retain_compatible(self, history: tuple[Shot, ...]) -> None:
        if not history or history[:len(self._history)] != self._history:
            self._layouts = ()
        else:
            self._layouts = tuple(compatible_layouts(self._layouts, history))
        self._history = history

    def record_sample(self) -> None:
        self.last_sample_size = len(self._layouts)
        self.last_distinct_layouts = len({frozenset(layout) for layout in self._layouts})
        self.last_fallback = None

    def fallback_shot(self, history: tuple[Shot, ...], rng: Random) -> Cell:
        scores = placement_density(history)
        if scores:
            self.last_fallback = "density"
            return min(scores, key=lambda cell: (-scores[cell], cell))
        self.last_fallback = "random"
        return choose_random_shot(history, rng)
