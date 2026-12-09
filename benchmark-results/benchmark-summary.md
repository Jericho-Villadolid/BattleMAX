# BattleMAX held-out benchmark

| Policy | Layouts | Mean shots | Median shots | Median decision (ms) | P95 decision (ms) | Density fallback | Random fallback | Decisions with ≤3 distinct fleets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| random | 100 | 95.02 | 96.00 | 0.007 | 0.008 | 0.00% | 0.00% | — |
| density | 100 | 51.51 | 51.50 | 0.342 | 0.581 | 0.00% | 0.00% | — |
| greedy | 100 | 46.60 | 46.00 | 0.849 | 1.367 | 0.00% | 0.00% | 4.61% |
| expectimax | 100 | 49.26 | 49.00 | 6.540 | 15.606 | 0.00% | 0.00% | 7.45% |

| Paired comparison | Layouts | Mean difference (shots) | 95% bootstrap interval |
| --- | ---: | ---: | ---: |
| Expectimax minus greedy | 100 | 2.66 | [-0.05, 5.32] |
| Expectimax minus density | 100 | -2.25 | [-4.58, 0.09] |

Negative differences mean Expectimax used fewer shots.
Decision times and fallback rates pool all shots.
