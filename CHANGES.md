# Review fixes

Each item below matches the numbered findings from the code review.

| # | Finding | Fix |
| --- | --- | --- |
| 1 | Sampler returned near-identical fleets (1 distinct placement for the four largest ships) | `sample_layouts` now uses randomized restarts, canonical dedupe and an `exclude` set. Result: 27–29 distinct placements per ship in 32 samples. |
| 2 | Pool collapsed to a few layouts and refilled only when empty | New `LayoutPool` filters contradicted layouts and tops up to `sample_size` every decision. |
| 3 | ~17% of decisions silently fell back to random | The search is constraint-driven: it assigns each observed hit/sunk cell to a ship first. Fallback rate in the 100-layout benchmark is 0%, and the rate is now reported (`fallbacks`, benchmark column, test). |
| 4 | No competent baseline | Added `ai/density_policy.py` and a Density row plus extra paired comparisons in the benchmark. |
| 5 | Greedy ignored `--sample-size` in the game | `desktop.py` passes `sample_size` to `GreedyPolicy`. |
| 6 | AI-thread exception crashed the game | The result is wrapped in try/except and falls back to a random shot with a logged message. |
| 7 | Debug print every shot | Gated behind `BATTLEMAX_DEBUG_TIMING=1`. |
| 8 | Stateful policies could leak layouts between matches | `LayoutPool` resets when a history does not extend the previous one. |
| 9 | `Match` could be broken by editing a board after creation | `Board.lock()`; `Match` locks both boards. |
| 10 | Expectimax candidates blind to unsampled cells | Mitigated by 1–3: the pool is diverse and always full. No separate change. |
| 11 | Tuning depended on wall-clock time and noise | Selection picks the cheapest config within one standard error of the best; target is a `--target-seconds` flag; `benchmark-paper-settings.json` regenerated for the new sampler. |
| 12 | Tuning ran every policy per trial | `benchmark(policies=...)`; tuning runs Expectimax only. |
| 13 | `benchmark-results/` not committed; timing table unreproducible | Results committed; evaluation is resumable (`--time-limit`); the old one-off timing table is replaced by benchmark timings. |
| 14 | Stale README quick start | Fixed. |
| 15 | Dead code in `enumerate_layouts` | Removed. |
| – | CLI showed no board, only random opponent, no EOF handling | Board display, `--opponent`, clean exit on EOF/Ctrl-C. |
| – | `ship_cells` treated any non-"H" direction as vertical | Raises `ValueError`. |
| – | Thin tests (19) | 46 tests: sampler quality, pool, resets, fallbacks, density, locking, benchmark tools, settings, CLI. |

## Result worth knowing

With the sampler fixed, Expectimax (47.16 shots), Greedy (47.30) and Density (46.86) are statistically indistinguishable on 100 held-out fleets. The README now says so.
