# Re-analysis for the mock review of 2026-12-07 (exploratory, no new episodes)

## E1. Equivalence with a margin of +-5 points (TOST via the task-level 90% interval)

| policy | study | comparison | n | second | first | diff | 95% | 90% | equivalent within 5? |
|---|---|---|---|---|---|---|---|---|---|
| pi05_libero | robot layer, sensor-like errors | backward+robot vs fwd+rej+ref+robot | 800 | 92.0 | 93.2 | +1.2 | [-2.9, +6.0] | [-2.2, +5.1] | no |
| pi05_libero | robot layer, sensor-like errors | backward (no robot) vs fwd+rej+ref+robot | 800 | 92.0 | 88.6 | -3.4 | [-7.5, +0.9] | [-6.9, +0.1] | no |
| openvla_oft | robot layer, sensor-like errors | backward+robot vs fwd+rej+ref+robot | 800 | 92.6 | 90.4 | -2.2 | [-6.6, +2.5] | [-5.9, +1.6] | no |
| openvla_oft | robot layer, sensor-like errors | backward (no robot) vs fwd+rej+ref+robot | 800 | 92.6 | 73.0 | -19.6 | [-26.8, -12.2] | [-25.5, -13.6] | no |
| pi05_libero | LIBERO-Plus variants, exact depth | backward vs forward | 1599 | 90.7 | 89.7 | -1.0 | [-4.7, +2.4] | [-4.2, +1.8] | yes |

## E2. Depth scale +5% at yaw +45 (forward warp, pi0.5, states 0-4)

Holm over all 34 perturbation cells of Table 2:

| camera | perturbation | n | exact | perturbed | diff [95%] | p | Holm |
|---|---|---|---|---|---|---|---|
| yaw+45 | erot2 | 200 | 80.0 | 79.0 | -1.0 [-7.5, +5.0] | 0.883 | 1 |
| yaw+45 | erot5 | 200 | 80.0 | 76.0 | -4.0 [-10.0, +2.0] | 0.244 | 1 |
| yaw+45 | erot10 | 200 | 80.0 | 71.5 | -8.5 [-16.0, -1.0] | 0.0481 | 1 |
| yaw+45 | etr2 | 200 | 80.0 | 82.0 | +2.0 [-3.0, +8.0] | 0.629 | 1 |
| yaw+45 | etr5 | 200 | 80.0 | 77.5 | -2.5 [-8.0, +3.0] | 0.494 | 1 |
| yaw+45 | dsc5 | 200 | 80.0 | 87.0 | +7.0 [+0.5, +14.0] | 0.0711 | 1 |
| yaw+45 | dsc10 | 200 | 80.0 | 85.0 | +5.0 [-2.5, +12.5] | 0.257 | 1 |
| yaw+45 | dscm5 | 200 | 80.0 | 73.5 | -6.5 [-13.0, -0.5] | 0.0612 | 1 |
| yaw+45 | ds2 | 200 | 80.0 | 77.0 | -3.0 [-8.0, +2.0] | 0.347 | 1 |
| yaw+45 | ds5 | 200 | 80.0 | 73.5 | -6.5 [-12.5, -0.5] | 0.0624 | 1 |
| yaw+45 | dn1 | 200 | 80.0 | 53.5 | -26.5 [-35.5, -17.5] | 0.0001 | 0.0034 |
| yaw+45 | dn3 | 200 | 80.0 | 46.0 | -34.0 [-46.0, -22.0] | 0.0001 | 0.0034 |
| yaw+45 | dh10 | 200 | 80.0 | 73.0 | -7.0 [-11.5, -2.5] | 0.0114 | 0.342 |
| yaw+45 | dh30 | 200 | 80.0 | 54.0 | -26.0 [-33.5, -19.0] | 0.0001 | 0.0034 |
| yaw+45 | dn1+med | 200 | 80.0 | 74.0 | -6.0 [-12.5, +0.5] | 0.104 | 1 |
| yaw+45 | dn3+med | 200 | 80.0 | 49.5 | -30.5 [-40.0, -21.0] | 0.0001 | 0.0034 |
| yaw+45 | dh30+fill | 200 | 80.0 | 72.0 | -8.0 [-14.5, -1.5] | 0.0311 | 0.902 |
| pitch+20 | erot2 | 200 | 89.5 | 89.0 | -0.5 [-5.0, +4.0] | 1 | 1 |
| pitch+20 | erot5 | 200 | 89.5 | 90.0 | +0.5 [-4.0, +5.0] | 1 | 1 |
| pitch+20 | erot10 | 200 | 89.5 | 82.5 | -7.0 [-13.5, -1.5] | 0.0352 | 0.986 |
| pitch+20 | etr2 | 200 | 89.5 | 88.5 | -1.0 [-5.5, +4.0] | 0.846 | 1 |
| pitch+20 | etr5 | 200 | 89.5 | 91.5 | +2.0 [-2.5, +7.0] | 0.545 | 1 |
| pitch+20 | dsc5 | 200 | 89.5 | 92.5 | +3.0 [-0.5, +7.0] | 0.211 | 1 |
| pitch+20 | dsc10 | 200 | 89.5 | 91.5 | +2.0 [-1.5, +5.5] | 0.43 | 1 |
| pitch+20 | dscm5 | 200 | 89.5 | 91.5 | +2.0 [-2.0, +6.0] | 0.49 | 1 |
| pitch+20 | ds2 | 200 | 89.5 | 91.0 | +1.5 [-2.5, +6.0] | 0.66 | 1 |
| pitch+20 | ds5 | 200 | 89.5 | 87.0 | -2.5 [-6.5, +1.0] | 0.308 | 1 |
| pitch+20 | dn1 | 200 | 89.5 | 87.0 | -2.5 [-7.5, +2.5] | 0.448 | 1 |
| pitch+20 | dn3 | 200 | 89.5 | 86.5 | -3.0 [-10.0, +3.0] | 0.478 | 1 |
| pitch+20 | dh10 | 200 | 89.5 | 88.0 | -1.5 [-6.0, +3.0] | 0.69 | 1 |
| pitch+20 | dh30 | 200 | 89.5 | 84.5 | -5.0 [-11.5, +1.0] | 0.162 | 1 |
| pitch+20 | dn1+med | 200 | 89.5 | 90.5 | +1.0 [-3.0, +5.5] | 0.821 | 1 |
| pitch+20 | dn3+med | 200 | 89.5 | 86.0 | -3.5 [-8.5, +1.0] | 0.259 | 1 |
| pitch+20 | dh30+fill | 200 | 89.5 | 91.0 | +1.5 [-3.5, +6.5] | 0.692 | 1 |

Net episode gain of scale +5% over exact depth at yaw +45: +14 episodes over 40 tasks; tasks with a net gain: 11, with a net loss: 6; largest per-task gains: [('libero_10/1', 4), ('libero_10/0', 3), ('libero_goal/3', 3), ('libero_spatial/4', 2), ('libero_spatial/7', 2)]; the five largest account for 14 of 20 gained episodes (gross).
Pooled over both cameras: depth scaled up (+5%, +10%) +4.2 [+1.0, +7.9] (n=800); scaled down (-5%) -2.2 [-6.2, +1.5] (n=400).
