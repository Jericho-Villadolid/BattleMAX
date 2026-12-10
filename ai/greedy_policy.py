from random import Random

from ai.belief_state import (
    Cell,
    LayoutPool,
    Shot,
    outcome_probabilities,
)
from ai.random_policy import choose_random_shot
from config import BOARD_SIZE, FLEET


class GreedyPolicy:
    """Choose shots from a fleet sample scoped to one match."""

    def __init__(self, *, sample_size: int = 128) -> None:
        if sample_size < 1:
            raise ValueError("Sample size must be positive.")
        self.sample_size = sample_size
        self._pool = LayoutPool(BOARD_SIZE, FLEET, sample_size)

    @property
    def fallbacks(self) -> int:
        """Decisions where no compatible fleet was found and the shot was random."""
        return self._pool.empty_decisions

    def __call__(self, shot_history: tuple[Shot, ...], rng: Random) -> Cell:
        layouts = self._pool.update(shot_history, rng)
        if not layouts:
            return choose_random_shot(shot_history, rng)

        probabilities = outcome_probabilities(BOARD_SIZE, layouts, shot_history)
        if not probabilities:
            raise ValueError("No untried cells remain.")

        def shot_rank(cell: Cell) -> tuple[float, int, int]:
            ship_probability = 1.0 - probabilities[cell].get(("miss", None), 0.0)
            row, col = cell
            return -ship_probability, row, col

        return min(probabilities, key=shot_rank)
