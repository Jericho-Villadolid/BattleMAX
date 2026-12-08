# BattleMAX

BattleMAX is a single-player Battleship game with a 10×10 board, SNES-inspired pixel art, and three AI opponents. The project also includes a terminal prototype and a reproducible benchmark for its Expectimax policy.

## Quick start

Use Python 3.10 or newer. Clone the desktop branch and run these commands from the repository root:

```sh
git clone --branch feature/game-polish https://github.com/Jericho-Villadolid/BattleMAX.git
cd BattleMAX
python -m pip install -r requirements.txt
python desktop.py
```

If you already have the repository, run `git fetch origin` and `git switch feature/game-polish` before installing dependencies. On Windows, use `py` in place of `python` if that's how you launch Python.

## Play the desktop game

1. Open **Play** and choose **Random**, **Greedy**, or **Expectimax**.
2. Click **Your fleet** to place ships. The preview shows the next ship's position and orientation, and marks invalid placements. Use **Randomize** to fill the board at once.
3. Select **Start Battle** once all five ships are placed. You fire first. Click an untried cell on the **Targeting grid**.
4. A hit or sink earns another shot unless it ends the match. A miss passes the turn. Sink all five opposing ships to win.
5. After the final sink, choose **Play Again** to set up another fleet against the same opponent, or **Main Menu** to choose a different one.

The highlighted grid shows whose turn it is. Each board shows how many ships remain, and the shot log names the last coordinate and outcome. Enemy hulls appear only after they sink.

### Controls

| Action | Mouse | Keyboard |
| --- | --- | --- |
| Navigate the main menu or opponent list | Hover and click | Up / Down, then Enter |
| Place a ship or fire | Click the appropriate grid | — |
| Rotate the next ship | **Rotate** | Space |
| Randomize or clear your fleet | **Randomize** or **Clear** | R or C |
| Undo the last placement | Hook-arrow button in the fleet roster | Backspace |
| Start battle | **Start Battle** | Enter |
| Open or close fleet setup options | Top-right menu button | Esc |
| Pause or resume during a match | **Pause** or **Resume** | Esc, or Enter to resume |
| Play again or return to the main menu | **Play Again** or **Main Menu** | Enter or Esc |

### Presentation and settings

- Animated pixel-art ships bob on the water, flash on impact, and sink when destroyed. Wreck outlines and persistent shot markers keep the board readable after the effects finish.
- The main menu includes **How to Play**, **Settings**, and **Credits**. During fleet placement, the top-right menu opens **Game Options** without clearing your fleet.
- **Music** and **Sound effects** have separate volume controls. **Reduced Motion** disables ship bobbing, hit flashes, and animated shot effects while keeping shot markers and sunk ships visible. The game remembers these settings between launches.
- Asset sources and licenses are listed in [`assets/CREDITS.md`](assets/CREDITS.md).

## AI opponents

| Opponent | How it chooses a shot |
| --- | --- |
| **Random** | Chooses an untried cell at random. |
| **Greedy** | Chooses a cell with the highest estimated hit probability. |
| **Expectimax** | Looks ahead at possible shot outcomes to minimize the expected shots needed to sink the fleet. |

The command-line opponent option sets the initial highlight in the desktop opponent menu. You can still select another opponent there.

```sh
python desktop.py --opponent expectimax --depth 2 --sample-size 32 --candidate-limit 6
```

### Fleet probability model

The model enumerates legal fleets exactly on small boards. On the 10×10 board, it uses seeded randomized backtracking to collect fleets consistent with the observed shots. The standalone model defaults to at most 128 layouts and a budget of 25,000 placement checks per search. Each sampled layout contributes equally. The search can overrepresent layouts that share early placements and can return a partial or empty sample when it reaches the budget.

Expectimax shortlists likely shots and branches on miss, hit, or sink with the reported ship length. Each branch keeps only sampled fleets that would produce the observed feedback. Every shot costs one, and after a miss the search resumes at the AI's next opportunity to fire. A sunk fleet has zero remaining cost. At the lookahead limit, the policy estimates the remaining cost by simulating greedy shots using only the feedback available along that branch. If the bounded sampler finds no compatible layouts, the AI chooses a random untried cell.

### Demo timing

One recorded Expectimax desktop demo measured layout filtering, resampling, and search against a target of 0.5 seconds per decision.

| Depth | Sample size | Candidate limit | Decisions | Median | Maximum | Over 0.5 s |
| --- | --- | --- | --- | --- | --- | --- |
| 2 | 32 | 6 | 90 | 0.054046 s | 0.115374 s | 0 |

Decision times vary with hardware and system load.

## Terminal prototype

Run `python main.py` from the repository root to play against the seeded random opponent. Enter `M` to place ships manually or `R` to randomize. Enter a starting cell and direction such as `B4 H` or `B4 V` for placement, then a coordinate such as `C7` to fire.

## Tests and benchmark

Run the test suite:

```sh
python -m unittest discover -s tests -v
```

Reproduce the paper benchmark using the checked-in tuning settings:

```sh
python evaluate_benchmark.py --tuning benchmark-paper-settings.json --layouts 100 --output-dir benchmark-results
```

The benchmark runs Random, Greedy, and Expectimax independently against the same 100 held-out fleets. Greedy and Expectimax use the same fleet sample size. The checked-in settings were selected on a separate tuning set.

- `benchmark-results/benchmark-final.json` records seeds, policy settings, shots to sink, and decision times.
- `benchmark-results/benchmark-summary.md` summarizes the policies and reports the paired Expectimax-minus-Greedy result with a 95% bootstrap interval. A negative difference means Expectimax used fewer shots.

The fixed settings and seeds reproduce the shot counts and paired interval.
