"""Compatibility facade forwarding local online learning to atomic JSON persistence."""

from __future__ import annotations

from pathlib import Path

from ai.genetic_persistence import (
    MAX_ARCHIVE_SIZE,
    GeneticState,
    GeneticStateStore,
    load_genetic_state,
    save_genetic_state,
)
from ai.genetic_policy import GeneticPolicy
from game.engine import Match


class GeneticLearning:
    """Share local atomic JSON learning state between desktop and terminal games."""

    def __init__(self, path: Path | None = None) -> None:
        self.store = GeneticStateStore(path)
        self.path = self.store.path

    def policy(self) -> GeneticPolicy:
        return self.store.make_policy()

    def record_match(
        self,
        match: Match,
        *,
        time_budget_seconds: float = 20.0,
        evolve: bool = True,
    ) -> dict:
        return self.store.record_match_and_evolve(
            match,
            time_budget_seconds=time_budget_seconds,
            evolve=evolve,
        )


__all__ = [
    "GeneticLearning",
    "GeneticState",
    "GeneticStateStore",
    "MAX_ARCHIVE_SIZE",
    "load_genetic_state",
    "save_genetic_state",
]