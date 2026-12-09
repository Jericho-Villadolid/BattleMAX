# BattleMAX

BattleMAX is a single-player Battleship game with a 10×10 board, SNES-inspired pixel art, and four AI opponents. The project also includes a terminal prototype and a reproducible benchmark for its Expectimax policy.

## Quick start

Use Python 3.10 or newer. Clone the repository, install the dependencies, and launch the desktop game.

```sh
git clone https://github.com/Jericho-Villadolid/BattleMAX.git
cd BattleMAX
python -m pip install -r requirements.txt
python desktop.py
```

If you already have the repository, switch to `main` and pull the latest changes before installing dependencies. On Windows, use `py` in place of `python` if that's how you launch Python.

## Play the desktop game

1. Open **Play** and choose **Random**, **Greedy**, **Expectimax**, or **Genetic Algorithm**.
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
| **Greedy** | Chooses a cell with the highest estimated hit probability. |
| **Expectimax** | Looks ahead at possible shot outcomes to minimize the expected shots needed to sink the fleet. |
| **Genetic Algorithm** | Uses a strategy trained by a genetic algorithm to score untried cells. |

The command-line opponent option sets the initial highlight in the desktop opponent menu. You can still select another opponent there.

```sh
python desktop.py --opponent expectimax --depth 2 --sample-size 32 --candidate-limit 6
```

To start with **Genetic Algorithm** highlighted, run `python desktop.py --opponent genetic`.

### Genetic Algorithm

Each chromosome contains weights for three shot-scoring features: legal ship arrangements, Manhattan proximity to unresolved hits, and a checkerboard preference. The strategy uses separate weights when searching for ships and when following up on a hit. During a match it updates those features from the latest hit, miss, or sink and fires at the highest-scoring untried cell.

The weights are trained offline. The genetic algorithm uses tournament selection, crossover, and mutation. It evaluates every candidate on the same seeded simulated positions, split evenly between opening boards and midgame shot histories. Fitness is the mean number of additional shots needed to sink the fleet. The game starts from the trained weights in `ai/genetic_strategy.json`.

Retrain and replace the supplied weights:

```sh
python train_genetic.py
```

The default run evolves 20 chromosomes over 14 generations on 32 seeded positions. The trainer records its seeds, fitness by generation, and final weights. It keeps the arrangement and checkerboard weights active during the hunt and the arrangement and proximity weights active when following up on hits.

### Learning from completed matches

After each completed match against **Genetic Algorithm**, BattleMAX stores the player's fleet, the computer's shots and feedback, and the outcome in `genetic-learning.sqlite3` alongside the game settings. Desktop and terminal share this local file. The computer reads the player's fleet for replay only after the match ends. Quitting an unfinished match leaves it out of training.

A short genetic search tests new weights on up to six recent player fleets, starting both from a fresh board and, when available, from a prefix of the recorded shots. A candidate replaces the current weights only if it uses fewer shots across those replays and does at least as well in aggregate on two simulated boards. The next match uses the saved weights. A match can add useful replay data even when it leaves the weights unchanged. The file retains the latest 12 completed matches.


### Fleet probability model

Greedy and Expectimax use the same configured sample size in the desktop game and the benchmark. The sampler starts a fresh randomized search for each fleet, checks the most constrained revealed cells first, and shares a budget of 25,000 placement checks per refill. Both policies retain layouts that reproduce all shot feedback and top up the pool before each decision. A restarted or changed shot history clears that pool.

The sampler approximates the distribution of legal fleets. Each draw carries equal weight, so the same fleet can appear more than once, especially late in a match. The benchmark records the number of distinct layouts as well as the total number of draws.

Expectimax branches on miss, hit, or sink with the reported ship length. Each shot costs one, and a simulated greedy rollout estimates the remaining cost at the lookahead limit using the fleets in that branch. A small branch can still make the rollout optimistic. Expectimax can shoot the best placement-density target when that cell is absent from the sample.

With `--branch-sample-size 8`, Expectimax adds compatible fleets during lookahead to branches with fewer than four distinct layouts, targeting eight when possible. The parent sample still determines each outcome's probability. The added fleets inform the continuation estimate, and the greedy rollout does not draw additional fleets. Each branch refill checks at most 512 placements. Refills are opt-in in both `desktop.py` and `main.py` because the tested variant took more shots than Greedy and increased decision time.

Placement density counts legal individual ship placements, weights them by the number of ships of each length still afloat, and favors placements that extend known hits. It serves as an independent benchmark opponent and as the fallback when a sampled policy has no fleet-derived shot. If placement density also has no target, the policy picks an untried cell at random.

## Terminal prototype

Run `python main.py` to play the seeded random opponent, or choose one with `python main.py --opponent expectimax`. The choices are `random`, `density`, `greedy`, `expectimax`, and `genetic`.

Enter `M` to place ships manually or `R` to randomize. Use a starting cell and direction such as `B4 H` or `B4 V` for placement, then a coordinate such as `C7` to fire. The terminal shows your fleet and both players' shot markers without revealing the opponent's unhit ships. Press Ctrl-C or send EOF to leave the game.

## Tests and benchmark

Install the dependencies from the quick start, then run the tests:

```sh
python -m unittest discover -s tests -v
```

Reproduce the original held-out benchmark with the supplied settings:

```sh
python evaluate_benchmark.py --tuning benchmark-paper-settings.json --layouts 100 --output-dir benchmark-results
```

The benchmark runs Random, Placement Density, Greedy, and Expectimax against the same 100 held-out fleets. The [raw results](benchmark-results/benchmark-final.json) include seeds, shots, decision times, and sample diagnostics. The [summary](benchmark-results/benchmark-summary.md) reports median and p95 decision time, fallback rates, the share of decisions with at most three distinct fleets, and paired comparisons of Expectimax against Greedy and Placement Density. Timing depends on hardware and system load.

Greedy had the lowest mean shot count in this run. The 95% paired bootstrap intervals for Expectimax against Greedy and Placement Density both include zero.

Reproduce the original tuning on a separate set of 100 fleets:

```sh
python tune_benchmark.py --layouts 100 --branch-sample-size 0 --output benchmark-results/tuning.json
```

Tuning runs only Expectimax. It selects the lowest mean shot count, breaking exact ties by smaller sample size and then fewer candidates. It records timing for each trial. Small differences between settings can reflect the choice of tuning fleets.

Compare Expectimax with and without branch refills on 100 fresh fleets:

```sh
python evaluate_benchmark.py --compare-branch-refill --tuning benchmark-paper-settings.json --layouts 100 --output-dir benchmark-results/branch-refill
```

The [branch-refill results](benchmark-results/branch-refill/benchmark-summary.md) include Greedy and the other baselines. Both Expectimax versions use the same initial sample size, depth, and candidate limit. Their only settings difference is whether simulated branches can add fleets.

Compare the trained Genetic Algorithm strategy with Greedy and Placement Density on 100 fleets separate from training:

```sh
python benchmark.py --layouts 100 --fleet-seed 4601 --targeting-seed 4602 --policies density greedy genetic --sample-size 40 --output benchmark-results/genetic-strategy/benchmark.json
```

See the [strategy benchmark summary](benchmark-results/genetic-strategy/summary.md) and [raw results](benchmark-results/genetic-strategy/benchmark.json). The earlier [fleet-evolution results](benchmark-results/genetic/summary.md) document the previous implementation.
