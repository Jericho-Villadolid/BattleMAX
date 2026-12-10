# BattleMAX Genetic Algorithm benchmark

| Policy | Layouts | Mean shots | P95 decision (ms) | Fallback rate |
| --- | ---: | ---: | ---: | ---: |
| Placement Density | 100 | 48.63 | 0.54 | 0.00% |
| Greedy | 100 | 46.64 | 1.86 | 0.00% |
| Genetic Algorithm | 100 | 46.18 | 3.43 | 0.00% |

| Paired comparison | Mean shot difference | 95% bootstrap interval |
| --- | ---: | ---: |
| Genetic Algorithm minus Greedy | -0.46 | [-2.95, 2.07] |
| Genetic Algorithm minus Placement Density | -2.45 | [-5.15, 0.25] |

Negative differences favor Genetic Algorithm. Timing varies with hardware and load.
The first 30 fleets were used in the initial pilot and are included in this 100-fleet comparison.
