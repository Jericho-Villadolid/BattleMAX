# BattleMAX
An Expectimax-Based Battleship AI with Heuristic Board Evaluation

## Terminal prototype

Play a 10×10 Battleship match against a seeded random opponent. Run this command from the repository root:

```bash
python main.py
```

- Enter `M` to place your fleet manually or `R` for random placement.
- For manual placement, enter a starting cell and direction. For example, `B4 H` places a ship horizontally starting at B4. Use `V` for vertical placement.
- You shoot first. Enter a coordinate such as `C7` to fire.
- A hit or sink earns another shot. A miss passes the turn. Sinking the final ship wins the match.

## Run the tests

```bash
python -m unittest discover -s tests -v
```

## Desktop match

From the repository root, install the dependency and launch the app:

```bash
python -m pip install -r requirements.txt
python desktop.py
```

To play against the greedy opponent:

```bash
python desktop.py --opponent greedy
```


- Click **Your fleet** to place ships. Press **Space** to rotate, **R** to
  randomize, or **C** to clear your placement.
- Press **Enter** when your fleet is ready. Click an untried cell on the
  **Targeting grid** to fire during your turn.
- A miss passes the turn. A hit or sink earns another shot unless it ends
  the match.
- Press **Enter** after the winner is shown to return to fleet placement.

## Fleet probability model

The model enumerates legal fleets exactly on small boards. On the 10×10
board it uses seeded, randomized backtracking to collect up to 128 fleets
consistent with the observed shots, with a budget of 25,000 placement
checks per search. Each returned fleet contributes equally to the outcome
estimates. The search can overrepresent layouts that share early placements,
and it can return a partial or empty sample when it reaches the budget.

## Expectimax opponent

```bash
python desktop.py --opponent expectimax --depth 2 --sample-size 32 --candidate-limit 6
```

Expectimax minimizes the expected number of its own shots needed to sink the
opposing fleet. It shortlists shots by estimated hit probability and branches
on miss, hit, or sunk with the reported ship length. Each branch keeps only the
sampled fleets that would produce that feedback. All layouts in the current
sample have equal weight.

Every shot costs one. After a miss, search resumes at the AI's next opportunity
to fire. A sunk fleet has zero remaining cost. After two shots of lookahead by
default, the policy estimates remaining cost by simulating greedy shots using
only the feedback that would be visible along each branch. Fleet sampling and
candidate shortlisting make the result approximate. If the bounded sampler
returns no layouts, the opponent fires at a random untried cell.

### Demo timing

Decision time includes layout filtering, any resampling, and search. The target
is 0.5 seconds per decision.


| Depth | Sample size | Candidate limit | Decisions | Median | Maximum | Over 0.5 s |
| --- | --- | --- | --- | --- | --- | --- |
| 2 | 32 | 6 | 90 | 0.054046 s | 0.115374 s | 0 |

A desktop match against Expectimax completed through the winner screen.

## Reproduce the paper benchmark

From the repository root, run:

```bash
python evaluate_benchmark.py --tuning benchmark-paper-settings.json --layouts 100 --output-dir benchmark-results
```

The benchmark runs random, greedy probability, and Expectimax independently
against the same 100 held-out fleets. Greedy and Expectimax use the same fleet
sample size. The checked-in settings were selected on a separate tuning set.

- `benchmark-results/benchmark-final.json` contains the seeds, policy settings,
  shots to sink, and decision time for every shot.
- `benchmark-results/benchmark-summary.md` contains the policy summary and
  the paired Expectimax-minus-greedy result with a 95% bootstrap interval.
  A negative difference means Expectimax used fewer shots.

The fixed settings and seeds reproduce the shot counts and paired interval.
Decision times vary with hardware and system load.