from dataclasses import astuple
from random import Random

from ai.belief_state import Shot
from ai.genetic_policy import MAX_WEIGHT, GeneticPolicy, Strategy
from game.board import Board


# Keep the proposal's three signals active where they apply. During targeting,
# the GA can drop the checkerboard preference to focus on finishing a ship.
MIN_TRAINING_WEIGHTS = (1, 1, 1, 1, 0)


def replay_shots(strategy: Strategy, board: Board, prefix: tuple[Shot, ...] = ()) -> int:
    """Count additional shots on a fresh board, starting from a recorded prefix."""
    history = list(prefix)
    for cell, outcome, sunk_length in prefix:
        if board.receive_shot(cell) != (outcome, sunk_length):
            raise ValueError("Recorded feedback does not match the saved fleet.")

    policy = GeneticPolicy(strategy)
    rng = Random(0)
    while not board.defeated:
        cell = policy(tuple(history), rng)
        history.append((cell, *board.receive_shot(cell)))
    return len(history) - len(prefix)


def crossover(first: Strategy, second: Strategy, rng: Random) -> Strategy:
    return Strategy(*(
        left if rng.getrandbits(1) else right
        for left, right in zip(astuple(first), astuple(second), strict=True)
    ))


def mutate(strategy: Strategy, rng: Random) -> Strategy:
    weights = list(astuple(strategy))
    for index, (weight, minimum) in enumerate(zip(weights, MIN_TRAINING_WEIGHTS, strict=True)):
        if rng.random() < 0.3:
            weights[index] = min(MAX_WEIGHT, max(minimum, weight + rng.choice((-4, -2, 2, 4))))
    return Strategy(*weights)
