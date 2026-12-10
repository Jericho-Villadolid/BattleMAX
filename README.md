# BattleMAX

BattleMAX is a single-player Battleship game with a 10×10 board, SNES-inspired pixel art, and three AI opponents. The project also includes a terminal prototype and a reproducible benchmark for its Expectimax policy.

## Quick start

Use Python 3.10 or newer. Clone the repository, then install the dependencies and launch the desktop game.

```sh
git clone https://github.com/Jericho-Villadolid/BattleMAX.git
cd BattleMAX
python -m pip install -r requirements.txt
python desktop.py
```

On Windows, use `py` in place of `python` if that's how you launch Python.

## Play the desktop game

1. Open **Play** and choose **Random**, **Greedy**, or **Expectimax**.
2. Select any ship in the **Fleet roster** and click a cell on **Your fleet** to place it. The preview shows the ship's orientation and marks invalid placements. The next available ship is selected automatically. Click a placed ship in the roster to retrieve it, or choose **Randomize** to fill the board.
3. Select **Start Battle** after placing all five ships. You fire first. Click an untried cell on the **Targeting grid**, or aim with the arrow keys and press Enter.
4. A hit or sink earns another shot unless it ends the match. A miss passes the turn. Sink all five opposing ships to win.
5. After the match, switch between **Opponent Stats** and **Your Stats** to compare shots fired and accuracy. Choose **Rematch** to keep your fleet and face a fresh enemy layout, **Reposition Fleet** to return to setup, or **Main Menu** to leave the match.

The highlighted grid shows whose turn it is. Each board shows how many ships remain, and the shot log reports the latest coordinate and outcome. Enemy hulls appear only after they sink.

### Controls

| Action | Mouse | Keyboard |
| --- | --- | --- |
| Navigate the main menu or opponent list | Hover and click | Up / Down, then Enter |
| Select or retrieve a ship | Click its row in the **Fleet roster** | — |
| Place the selected ship | Click **Your fleet** | — |
| Rotate the selected ship | **Rotate** | Space |
| Randomize or clear your fleet | **Randomize** or **Clear** | R or C |
| Start battle | **Start Battle** | Enter |
| Aim and fire | Click an untried cell on the **Targeting grid** | Arrow keys, then Enter |
| Open or close **Game Options** during setup or battle | Top-right menu button or **Back** | Esc |
| Switch post-match stats | **Opponent Stats** or **Your Stats** | Tab |
| Rematch, reposition, or return to the main menu | **Rematch**, **Reposition Fleet**, or **Main Menu** | Enter, P, or Esc |

### Presentation and settings

- Animated pixel-art ships bob on the water, flash on impact, and sink when destroyed. Wreck outlines and persistent shot markers keep the board readable after the effects finish.
- The game has menu and battle music, distinct victory and defeat themes, and UI and combat sound effects. Adjust **Music** and **Sound effects** separately in **Settings** or **Game Options**.
- The **Motion** setting switches between **Full** and **Reduced**. Reduced motion limits animation while keeping shot markers and sunk ships visible.
- **Display mode** offers **Windowed**, **Fullscreen**, and **Borderless**. Fullscreen and borderless use whole-number scaling to keep pixels evenly sized, with an ocean backdrop around the game area when space remains.
- Volume, motion, and display settings persist between launches.
- Asset sources and licenses are listed in [Asset Credits](assets/CREDITS.md).

## AI opponents

| Opponent | How it chooses a shot |
| --- | --- |
| **Random** | Chooses an untried cell at random. |
| **Greedy** | Chooses a cell with the highest estimated hit probability across a sample of compatible fleets. |
| **Expectimax** | Looks ahead at possible shot outcomes to minimize the expected shots needed to sink the fleet. |

The command-line opponent option sets the initial highlight in the desktop opponent menu. You can still select another opponent there.

```sh
python desktop.py --opponent expectimax --depth 2 --sample-size 32 --candidate-limit 6
```

### Fleet probability model

The model enumerates legal fleets exactly on small boards. On the 10×10 board it draws a sample of fleets consistent with the observed shots. Each sample comes from its own randomized, constraint-driven search: it first decides which ship owns each observed hit or sunk cell, then fills in the remaining ships at random. Samples are distinct and do not share a common prefix. The sampler is sequential rather than exactly uniform, so some layouts are still somewhat more likely to be drawn than others. Each sampled layout contributes equally.

A `LayoutPool` keeps the sample for one match. After every shot it drops layouts the new feedback contradicts and tops the pool back up to `sample_size`, so the policies never reason from a handful of survivors. The pool resets itself whenever it is handed a history that doesn't extend the previous one, so one policy object can play several matches. The search has a budget of 25,000 placement checks per call; if it still finds no compatible fleet, the policy fires at a random untried cell and counts that decision in its `fallbacks` property. The benchmark reports this count (it was 0 in the checked-in run).

Expectimax shortlists likely shots and branches on miss, hit, or sink with the reported ship length. Each branch keeps only sampled fleets that would produce the observed feedback. Every shot costs one, and after a miss the search resumes at the AI's next opportunity to fire. A sunk fleet has zero remaining cost. At the lookahead limit, the policy estimates the remaining cost by simulating greedy shots using only the feedback available along that branch. Branches that hold only one or two sampled fleets look nearly omniscient to that rollout, which makes deep estimates optimistic; keep `sample_size` well above `candidate_limit`.

### Baseline

`ai/density_policy.py` is a sampler-free baseline. It counts every legal placement of the ships still afloat, favors placements that cover unresolved hits, and shoots the cell with the highest count. It is included so the benchmark can show whether sampling and lookahead add anything beyond this standard approach.

### Debug timing

Set `BATTLEMAX_DEBUG_TIMING=1` to print each Expectimax decision time to the terminal. It is off by default.

## Terminal prototype

Run `python main.py` from the repository root to play in the terminal. Add `--opponent greedy` or `--opponent expectimax` to face a stronger AI (the default is random). Both boards are redrawn before each of your shots. Enter `M` to place ships manually or `R` to randomize. Enter a starting cell and direction such as `B4 H` or `B4 V` for placement, then a coordinate such as `C7` to fire.

## Tests and benchmark

Run the test suite (the settings tests need `pygame-ce` and skip themselves without it):

```sh
python -m unittest discover -s tests -v
```

Tune Expectimax on a separate set of fleets, then run the held-out evaluation with the checked-in settings:

```sh
python tune_benchmark.py --layouts 30 --output tuning.json
python evaluate_benchmark.py --tuning benchmark-paper-settings.json --layouts 100 --output-dir benchmark-results
```

Tuning keeps only configurations whose p95 decision time meets `--target-seconds` (default 0.5), then picks the cheapest one whose mean shots are within one standard error of the best. The time target depends on your hardware, so rerun tuning on a very different machine before trusting the checked-in settings. `evaluate_benchmark.py` checkpoints every five layouts; pass `--time-limit SECONDS` to pause and rerun the same command to resume.

The benchmark runs Random, Density, Greedy, and Expectimax independently against the same 100 held-out fleets. Greedy and Expectimax use the same fleet sample size. Results are checked in under `benchmark-results/`: `benchmark-final.json` records seeds, policy settings, shots to sink, decision times, and random-fallback counts, and `benchmark-summary.md` summarizes them with paired comparisons and 95% bootstrap intervals. A negative difference means the first policy used fewer shots.

Checked-in result (100 held-out fleets, depth 2, 16 samples, 6 candidates; times from a single-core container):

| Policy | Mean shots | Median decision | P95 decision |
| --- | ---: | ---: | ---: |
| Random | 95.02 | 0.008 ms | 0.013 ms |
| Density | 46.86 | 0.704 ms | 1.265 ms |
| Greedy | 47.30 | 2.906 ms | 5.641 ms |
| Expectimax | 47.16 | 26.690 ms | 75.678 ms |

All three informed policies are roughly 48 shots better than Random. The paired differences between Expectimax, Greedy, and Density are under half a shot, and every 95% interval spans zero, so this run does not show that lookahead helps. Decision times vary with hardware and system load.
