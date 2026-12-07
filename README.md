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