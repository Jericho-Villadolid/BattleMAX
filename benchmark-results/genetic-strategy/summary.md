# BattleMAX evolved targeting strategy benchmark

| Policy | Fleets | Mean shots | P95 decision (ms) |
| --- | ---: | ---: | ---: |
| Placement Density | 100 | 52.60 | 0.52 |
| Greedy | 100 | 45.56 | 2.09 |
| Genetic Algorithm | 100 | 47.73 | 0.54 |

| Paired comparison | Mean shot difference | 95% bootstrap interval |
| --- | ---: | ---: |
| Genetic Algorithm minus Greedy | 2.17 | [-0.67, 4.95] |
| Genetic Algorithm minus Placement Density | -4.87 | [-6.77, -2.92] |

Negative differences favor Genetic Algorithm. Timing varies with hardware and load.
The benchmark fleets are separate from the training fleets.
