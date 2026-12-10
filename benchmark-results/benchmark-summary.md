# BattleMAX held-out benchmark

| Policy | Layouts | Mean shots | Median shots | Median decision (ms) | P95 decision (ms) | Random fallbacks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| random | 100 | 95.02 | 96.00 | 0.008 | 0.013 | 0 of 9502 (0.0%) |
| density | 100 | 46.86 | 46.00 | 0.704 | 1.265 | 0 of 4686 (0.0%) |
| greedy | 100 | 47.30 | 45.50 | 2.906 | 5.641 | 0 of 4730 (0.0%) |
| expectimax | 100 | 47.16 | 45.50 | 26.690 | 75.678 | 0 of 4716 (0.0%) |

| Paired comparison | Layouts | Mean difference (shots) | 95% bootstrap interval |
| --- | ---: | ---: | ---: |
| Expectimax minus greedy | 100 | -0.14 | [-2.81, 2.52] |
| Expectimax minus density | 100 | 0.30 | [-2.51, 3.07] |
| Greedy minus density | 100 | 0.44 | [-2.48, 3.26] |

Negative differences mean the first policy used fewer shots.
Density is a sampler-free baseline that counts legal ship placements.
Random fallbacks are decisions where a sampled policy found no compatible fleet.
Decision times pool every shot, including extra shots after hits.
