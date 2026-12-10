from collections import Counter
from collections.abc import Iterable, Iterator
from random import Random

from game.board import ship_cells

Cell = tuple[int, int]
Placement = frozenset[Cell]
Layout = tuple[Placement, ...]
Feedback = tuple[str, int | None]
Shot = tuple[Cell, str, int | None]

def _placements_by_length(
    board_size: int, lengths: tuple[int, ...]
) -> dict[int, list[Placement]]:
    placements: dict[int, list[Placement]] = {}

    for length in dict.fromkeys(lengths):
        options = []
        directions = ("H",) if length == 1 else ("H", "V")

        for row in range(board_size):
            for col in range(board_size):
                for direction in directions:
                    cells = ship_cells((row, col), length, direction)
                    if all(r < board_size and c < board_size for r, c in cells):
                        options.append(frozenset(cells))

        placements[length] = options

    return placements


def enumerate_layouts(
    board_size: int, fleet: tuple[int, ...]
) -> Iterator[Layout]:
    """Yield complete, non-overlapping fleets for a square board."""
    if board_size < 1 or any(length < 1 for length in fleet):
        raise ValueError("Board size and ship lengths must be positive.")

    lengths = tuple(sorted(fleet, reverse=True))
    placements = _placements_by_length(board_size, lengths)

    def extend(
        layout: Layout, occupied: frozenset[Cell], previous_index: int
    ) -> Iterator[Layout]:
        depth = len(layout)
        if depth == len(lengths):
            yield layout
            return

        length = lengths[depth]
        first_index = 0
        if depth > 0 and length == lengths[depth - 1]:
            first_index = previous_index + 1

        options = placements[length]
        for index in range(first_index, len(options)):
            candidate = options[index]
            if occupied.isdisjoint(candidate):
                yield from extend(
                    (*layout, candidate), occupied | candidate, index
                )

    yield from extend((), frozenset(), -1)


def predict_feedback(
    layout: Layout, cell: Cell, previously_shot: set[Cell]
) -> Feedback:
    """Return the feedback for firing at an untried cell."""
    for ship in layout:
        if cell in ship:
            if ship.difference(previously_shot) == {cell}:
                return "sunk", len(ship)
            return "hit", None

    return "miss", None


def compatible_layouts(
    layouts: Iterable[Layout], shot_history: Iterable[Shot]
) -> Iterator[Layout]:
    """Yield layouts that reproduce all observed feedback in order."""
    history = tuple(shot_history)

    for layout in layouts:
        previously_shot: set[Cell] = set()
        for cell, outcome, sunk_length in history:
            if predict_feedback(layout, cell, previously_shot) != (
                outcome,
                sunk_length,
            ):
                break

            previously_shot.add(cell)
        else:
            yield layout


def outcome_probabilities(
    board_size: int,
    layouts: Iterable[Layout],
    shot_history: Iterable[Shot],
) -> dict[Cell, dict[Feedback, float]]:
    """Score untried cells using equally weighted compatible layouts."""
    candidates = tuple(layouts)
    if not candidates:
        raise ValueError("At least one compatible fleet layout is required.")

    tried = {cell for cell, _, _ in shot_history}
    probabilities: dict[Cell, dict[Feedback, float]] = {}

    for row in range(board_size):
        for col in range(board_size):
            cell = (row, col)
            if cell in tried:
                continue

            counts = Counter(
                predict_feedback(layout, cell, tried) for layout in candidates
            )
            probabilities[cell] = {
                feedback: count / len(candidates)
                for feedback, count in counts.items()
            }

    return probabilities


def canonical_layout(layout: Iterable[Placement]) -> Layout:
    """Order a fleet so equal fleets compare equal however they were built."""
    return tuple(sorted(layout, key=lambda ship: (-len(ship), sorted(ship))))


def _history_lookup(
    history: tuple[Shot, ...],
) -> dict[Cell, tuple[int, str, int | None]]:
    return {
        cell: (index, outcome, sunk_length)
        for index, (cell, outcome, sunk_length) in enumerate(history)
    }


def _placement_matches_history(
    placement: Placement,
    lookup: dict[Cell, tuple[int, str, int | None]],
) -> bool:
    """Check a single ship against the shots that landed on its cells."""
    on_ship = sorted(lookup[cell] + (cell,) for cell in placement if cell in lookup)
    tried_on_ship: set[Cell] = set()

    for _, outcome, sunk_length, cell in on_ship:
        expected = predict_feedback((placement,), cell, tried_on_ship)
        if expected != (outcome, sunk_length):
            return False
        tried_on_ship.add(cell)

    return True


def sample_layouts(
    board_size: int,
    fleet: tuple[int, ...],
    shot_history: Iterable[Shot],
    rng: Random,
    *,
    sample_size: int = 128,
    node_budget: int = 25_000,
    attempt_budget: int = 1_500,
    exclude: Iterable[Layout] = (),
) -> list[Layout]:
    """Collect distinct compatible fleets using randomized restarts.

    Every sample comes from its own depth-first search over freshly shuffled
    placements, so samples do not share a common prefix the way the output of
    one long backtracking pass does. Placements that cover observed hits are
    tried first, which keeps the search from burning its budget on dead ends.
    Layouts in ``exclude`` are never returned again. The search is sequential,
    not exactly uniform, and it stops early when ``node_budget`` placement
    checks have been spent, so it can return fewer than ``sample_size`` fleets.
    """
    if board_size < 1 or any(length < 1 for length in fleet):
        raise ValueError("Board size and ship lengths must be positive.")
    if sample_size < 1 or node_budget < 1 or attempt_budget < 1:
        raise ValueError("Sample size and budgets must be positive.")

    history = tuple(shot_history)
    required_cells = {cell for cell, outcome, _ in history if outcome != "miss"}
    lengths = tuple(sorted(fleet, reverse=True))
    lookup = _history_lookup(history)

    compatible: dict[int, list[Placement]] = {
        length: [
            option
            for option in options
            if _placement_matches_history(option, lookup)
        ]
        for length, options in _placements_by_length(board_size, lengths).items()
    }

    # For each ship length, which compatible placements cover each observed hit.
    covering: dict[int, dict[Cell, list[Placement]]] = {}
    for length, options in compatible.items():
        by_cell: dict[Cell, list[Placement]] = {}
        for option in options:
            for cell in option & required_cells:
                by_cell.setdefault(cell, []).append(option)
        covering[length] = by_cell

    seen: set[Layout] = {canonical_layout(layout) for layout in exclude}
    samples: list[Layout] = []
    budget = node_budget
    max_attempts = sample_size * 4 + 8

    def attempt() -> Layout | None:
        nonlocal budget
        attempt_nodes = attempt_budget
        shuffled = {
            length: rng.sample(options, len(options))
            for length, options in compatible.items()
        }

        def spend() -> bool:
            nonlocal budget, attempt_nodes
            if budget <= 0 or attempt_nodes <= 0:
                return False
            budget -= 1
            attempt_nodes -= 1
            return True

        def search(
            remaining: tuple[int, ...], layout: Layout, occupied: frozenset[Cell]
        ) -> Layout | None:
            uncovered = required_cells - occupied
            if len(uncovered) > sum(remaining):
                return None
            if not remaining:
                return layout if not uncovered else None

            if uncovered:
                # Constraint-driven: decide which ship owns the hardest hit cell.
                distinct = set(remaining)
                cell = min(
                    uncovered,
                    key=lambda c: sum(len(covering[n].get(c, ())) for n in distinct),
                )
                choices = [
                    (length, option)
                    for length in distinct
                    for option in covering[length].get(cell, ())
                ]
                rng.shuffle(choices)
            else:
                length = remaining[0]
                choices = [(length, option) for option in shuffled[length]]

            for length, option in choices:
                if not spend():
                    return None
                if occupied.isdisjoint(option):
                    rest = list(remaining)
                    rest.remove(length)
                    found = search(
                        tuple(rest), (*layout, option), occupied | option
                    )
                    if found is not None:
                        return found
            return None

        return search(lengths, (), frozenset())

    for _ in range(max_attempts):
        if len(samples) == sample_size or budget <= 0:
            break
        layout = attempt()
        if layout is None:
            continue
        layout = canonical_layout(layout)
        if layout in seen:
            continue
        seen.add(layout)
        samples.append(layout)

    return samples


class LayoutPool:
    """A match-scoped sample of fleets that stays full and stays consistent.

    The pool filters out layouts the newest feedback contradicts, then tops
    itself back up to ``sample_size`` with fresh samples. It resets itself
    whenever a history is not an extension of the previous one, such as at the
    start of a new match, so one instance cannot leak layouts between games.
    """

    def __init__(
        self,
        board_size: int,
        fleet: tuple[int, ...],
        sample_size: int,
        *,
        node_budget: int = 25_000,
    ) -> None:
        if sample_size < 1:
            raise ValueError("Sample size must be positive.")
        self.board_size = board_size
        self.fleet = fleet
        self.sample_size = sample_size
        self.node_budget = node_budget
        self.layouts: list[Layout] = []
        self.decisions = 0
        self.empty_decisions = 0
        self._seen: tuple[Shot, ...] = ()

    def update(self, shot_history: Iterable[Shot], rng: Random) -> list[Layout]:
        history = tuple(shot_history)
        if history[: len(self._seen)] != self._seen:
            self.layouts = []
        self._seen = history

        self.layouts = list(compatible_layouts(self.layouts, history))
        if len(self.layouts) < self.sample_size:
            self.layouts.extend(
                sample_layouts(
                    self.board_size,
                    self.fleet,
                    history,
                    rng,
                    sample_size=self.sample_size - len(self.layouts),
                    node_budget=self.node_budget,
                    exclude=self.layouts,
                )
            )

        self.decisions += 1
        if not self.layouts:
            self.empty_decisions += 1
        return self.layouts
