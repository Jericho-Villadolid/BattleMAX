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

- Click **Your fleet** to place ships. Press **Space** to rotate, **R** to
  randomize, or **C** to clear your placement.
- Press **Enter** when your fleet is ready. Click an untried cell on the
  **Targeting grid** to fire during your turn.
- A miss passes the turn. A hit or sink earns another shot unless it ends
  the match.
- Press **Enter** after the winner is shown to return to fleet placement.