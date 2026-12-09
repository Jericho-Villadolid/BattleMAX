# BattleMAX held-out benchmark

| Policy | Layouts | Mean shots | Median shots | Median decision (ms) | P95 decision (ms) | Density fallback | Random fallback | Decisions with ≤3 distinct fleets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| random | 100 | 96.09 | 97.00 | 0.007 | 0.008 | 0.00% | 0.00% | — |
| density | 100 | 49.49 | 51.00 | 0.269 | 0.537 | 0.00% | 0.00% | — |
| greedy | 100 | 48.77 | 48.00 | 0.685 | 1.255 | 0.00% | 0.00% | 4.57% |
| expectimax | 100 | 52.12 | 52.00 | 58.179 | 117.047 | 0.00% | 0.00% | 6.83% |
| expectimax-legacy | 100 | 50.11 | 48.00 | 6.515 | 15.998 | 0.00% | 0.00% | 8.16% |

| Paired comparison | Layouts | Mean difference (shots) | 95% bootstrap interval |
| --- | ---: | ---: | ---: |
| Expectimax minus greedy | 100 | 3.35 | [0.43, 6.27] |
| Expectimax minus density | 100 | 2.63 | [-0.17, 5.38] |
| Expectimax minus expectimax-legacy | 100 | 2.01 | [-0.74, 4.78] |

Negative differences mean Expectimax used fewer shots.
Decision times and fallback rates pool all shots.
