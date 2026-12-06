# Round 10: parameter sensitivity, robot layer, LIBERO-Plus cameras (exploratory)

Sources: ur5_vla_results_20261204_155050.tar.gz, ur5_vla_results_v100_20261205_211419.tar.gz

Requested by the audit of 2026-12-04. Not sealed; all statements are exploratory. Task-level intervals and tests.

# pi05_libero

## P1. Parameter sensitivity of the backward warp (yaw +45°, initial states 0–4)

Success (%) with the number of episodes; the centre (12 iterations, 3.0%) is the setting used in the paper.

**exact depth**

| growth iterations | margin 1.5% | margin 3.0% | margin 6.0% |
|---|---|---|---|
| 6 | 88.5 (200) | 89.0 (200) | 85.0 (200) |
| 12 | 92.5 (200) | 91.0 (200) | 88.0 (200) |
| 24 | 90.5 (200) | 92.0 (200) | 92.5 (200) |

| setting vs centre | pairs | centre | setting | difference (task-level 95%) | p |
|---|---|---|---|---|---|
| 6 it., 1.5% | 200 | 91.0 | 88.5 | -2.5 [-7.0, +2.5] | 0.434 |
| 6 it., 3.0% | 200 | 91.0 | 89.0 | -2.0 [-7.5, +4.0] | 0.637 |
| 6 it., 6.0% | 200 | 91.0 | 85.0 | -6.0 [-11.5, -1.0] | 0.0456 |
| 12 it., 1.5% | 200 | 91.0 | 92.5 | +1.5 [-3.5, +6.5] | 0.712 |
| 12 it., 6.0% | 200 | 91.0 | 88.0 | -3.0 [-7.0, +0.5] | 0.214 |
| 24 it., 1.5% | 200 | 91.0 | 90.5 | -0.5 [-6.0, +4.5] | 1 |
| 24 it., 3.0% | 200 | 91.0 | 92.0 | +1.0 [-4.0, +6.0] | 0.832 |
| 24 it., 6.0% | 200 | 91.0 | 92.5 | +1.5 [-5.0, +7.0] | 0.761 |

Largest drop from the centre: -6.0 points; largest gain: +1.5. Smallest Holm-corrected p over the 8 settings: 0.365. For scale, the centre against no correction is +15.0 [+3.0, +27.5].

**1% per-pixel noise**

| growth iterations | margin 1.5% | margin 3.0% | margin 6.0% |
|---|---|---|---|
| 6 | 89.5 (200) | 90.0 (200) | 85.5 (200) |
| 12 | 87.5 (200) | 86.5 (200) | 88.0 (200) |
| 24 | 92.0 (200) | 88.0 (200) | 88.0 (200) |

| setting vs centre | pairs | centre | setting | difference (task-level 95%) | p |
|---|---|---|---|---|---|
| 6 it., 1.5% | 200 | 86.5 | 89.5 | +3.0 [-2.5, +8.5] | 0.386 |
| 6 it., 3.0% | 200 | 86.5 | 90.0 | +3.5 [-1.0, +8.0] | 0.208 |
| 6 it., 6.0% | 200 | 86.5 | 85.5 | -1.0 [-6.5, +4.0] | 0.851 |
| 12 it., 1.5% | 200 | 86.5 | 87.5 | +1.0 [-3.5, +6.0] | 0.841 |
| 12 it., 6.0% | 200 | 86.5 | 88.0 | +1.5 [-3.0, +6.0] | 0.653 |
| 24 it., 1.5% | 200 | 86.5 | 92.0 | +5.5 [+2.0, +9.5] | 0.0168 |
| 24 it., 3.0% | 200 | 86.5 | 88.0 | +1.5 [-3.0, +6.5] | 0.684 |
| 24 it., 6.0% | 200 | 86.5 | 88.0 | +1.5 [-4.0, +7.0] | 0.733 |

Largest drop from the centre: -1.0 points; largest gain: +5.5. Smallest Holm-corrected p over the 8 settings: 0.134. For scale, the centre against no correction is +10.5 [-1.5, +23.0].

## P3. Robot layer (initial states 0–4)

“+robot”: the moving robot links are drawn into the corrected image as the training camera sees them, rendered by the simulator from the current joint state (an upper bound on a kinematic render).

| camera | depth error | none | forward | forward+robot | fwd+rej+ref | fwd+rej+ref+robot | backward | backward+robot |
|---|---|---|---|---|---|---|---|---|
| yaw+45 | none | 76.0 (200) | 80.0 (200) | 89.0 (200) | 60.0 (200) | 94.0 (200) | 91.0 (200) | 95.5 (200) |
| yaw+45 | sn2 | 76.0 (200) | 61.5 (200) | 83.0 (200) | 23.0 (200) | 92.0 (200) | 88.0 (200) | 93.5 (200) |
| yaw+45 | sn4 | 76.0 (200) | 45.5 (200) | 80.5 (200) | 2.5 (200) | 91.0 (200) | 83.5 (200) | 93.5 (200) |
| pitch+20 | none | 73.0 (200) | 89.5 (200) | 92.0 (200) | 88.0 (200) | 94.0 (200) | 94.5 (200) | 95.5 (200) |
| pitch+20 | sn2 | 73.0 (200) | 91.0 (200) | 88.0 (200) | 70.0 (200) | 91.5 (200) | 92.0 (200) | 94.5 (200) |
| pitch+20 | sn4 | 73.0 (200) | 84.0 (200) | 88.5 (200) | 39.0 (200) | 93.5 (200) | 91.0 (200) | 91.5 (200) |

**Comparisons with sensor-like errors (k = 2 and 4 pooled, both cameras)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| forward+robot vs forward | 800 | 70.5 | 85.0 | +14.5 [+9.4, +19.6] | 0.0001 | 0.0008 |
| fwd+rej+ref+robot vs fwd+rej+ref | 800 | 33.6 | 92.0 | +58.4 [+52.0, +64.6] | 0.0001 | 0.0008 |
| backward+robot vs backward | 800 | 88.6 | 93.2 | +4.6 [+1.5, +8.2] | 0.0083 | 0.0249 |
| backward+robot vs fwd+rej+ref+robot | 800 | 92.0 | 93.2 | +1.2 [-2.9, +5.9] | 0.657 | 0.657 |
| backward (no robot) vs fwd+rej+ref+robot | 800 | 92.0 | 88.6 | -3.4 [-7.4, +0.9] | 0.138 | 0.277 |
| backward+robot vs forward+robot | 800 | 85.0 | 93.2 | +8.2 [+4.0, +13.1] | 0.0007 | 0.0028 |
| backward+robot vs none | 800 | 74.5 | 93.2 | +18.8 [+11.8, +26.8] | 0.0001 | 0.0008 |
| fwd+rej+ref+robot vs none | 800 | 74.5 | 92.0 | +17.5 [+10.4, +25.4] | 0.0001 | 0.0008 |

**Comparisons with exact depth (both cameras)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| forward+robot vs forward | 400 | 84.8 | 90.5 | +5.8 [+1.8, +10.0] | 0.0145 | 0.058 |
| fwd+rej+ref+robot vs fwd+rej+ref | 400 | 74.0 | 94.0 | +20.0 [+12.0, +27.5] | 0.0001 | 0.0008 |
| backward+robot vs backward | 400 | 92.8 | 95.5 | +2.8 [+0.0, +6.2] | 0.142 | 0.427 |
| backward+robot vs fwd+rej+ref+robot | 400 | 94.0 | 95.5 | +1.5 [-1.2, +5.0] | 0.498 | 0.996 |
| backward (no robot) vs fwd+rej+ref+robot | 400 | 94.0 | 92.8 | -1.2 [-4.8, +2.5] | 0.596 | 0.996 |
| backward+robot vs forward+robot | 400 | 90.5 | 95.5 | +5.0 [+2.0, +8.0] | 0.0035 | 0.0175 |
| backward+robot vs none | 400 | 74.5 | 95.5 | +21.0 [+13.8, +29.0] | 0.0001 | 0.0008 |
| fwd+rej+ref+robot vs none | 400 | 74.5 | 94.0 | +19.5 [+12.5, +27.3] | 0.0001 | 0.0008 |

## P2. LIBERO-Plus camera variants (1,599 variants, one episode each, initial state 0)

The variants are re-implemented from the published camera transform of LIBERO-Plus on the original LIBERO scenes; they are not run with the LIBERO-Plus code base.

**By suite**

| group | none | forward | backward |
|---|---|---|---|
| libero_spatial | 77.9 (376) | 93.6 (376) | 96.8 (376) |
| libero_object | 92.2 (396) | 95.5 (396) | 90.7 (396) |
| libero_goal | 79.7 (408) | 91.4 (408) | 91.7 (408) |
| libero_10 | 53.5 (419) | 83.1 (419) | 80.7 (419) |
| all | 75.5 (1599) | 90.7 (1599) | 89.7 (1599) |

**By LIBERO-Plus difficulty level**

| group | none | forward | backward |
|---|---|---|---|
| level 1 | 97.5 (199) | 97.0 (199) | 100.0 (199) |
| level 2 | 90.8 (360) | 97.5 (360) | 97.8 (360) |
| level 3 | 77.8 (325) | 92.3 (325) | 96.3 (325) |
| level 4 | 72.4 (228) | 91.2 (228) | 92.1 (228) |
| level 5 | 55.0 (487) | 81.9 (487) | 74.1 (487) |
| all | 75.5 (1599) | 90.7 (1599) | 89.7 (1599) |

**By kind of change**

| group | none | forward | backward |
|---|---|---|---|
| direction | 92.2 (294) | 94.2 (294) | 95.9 (294) |
| distance | 75.4 (313) | 90.7 (313) | 89.1 (313) |
| orbit | 70.6 (992) | 89.7 (992) | 88.1 (992) |
| all | 75.5 (1599) | 90.7 (1599) | 89.7 (1599) |

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| backward vs none | 1599 | 75.5 | 89.7 | +14.3 [+6.9, +21.9] | 0.0012 | 0.0024 |
| forward vs none | 1599 | 75.5 | 90.7 | +15.3 [+8.3, +22.6] | 0.0001 | 0.0003 |
| backward vs forward | 1599 | 90.7 | 89.7 | -1.0 [-4.6, +2.3] | 0.627 | 0.627 |

Uncorrected success over 1599 variants: 75.5%. Published uncorrected figures for this policy on these variants: 72.0–76.5%. Ours is within 6 points, so the re-implementation is consistent with the benchmark.
Camera displacement: median 44 cm, maximum 112 cm.

# openvla_oft

## P3. Robot layer (initial states 0–4)

“+robot”: the moving robot links are drawn into the corrected image as the training camera sees them, rendered by the simulator from the current joint state (an upper bound on a kinematic render).

| camera | depth error | none | forward | forward+robot | fwd+rej+ref | fwd+rej+ref+robot | backward | backward+robot |
|---|---|---|---|---|---|---|---|---|
| yaw+45 | none | 59.0 (200) | 72.5 (200) | 83.5 (200) | 82.5 (200) | 94.0 (200) | 70.0 (200) | 92.0 (200) |
| yaw+45 | sn2 | 59.0 (200) | 51.5 (200) | 83.0 (200) | 57.5 (200) | 93.0 (200) | 58.0 (200) | 86.5 (200) |
| yaw+45 | sn4 | 59.0 (200) | 41.0 (200) | 80.0 (200) | 40.0 (200) | 90.5 (200) | 47.5 (200) | 86.5 (200) |
| pitch+20 | none | 71.0 (200) | 84.5 (200) | 89.0 (200) | 92.5 (200) | 97.0 (200) | 93.0 (200) | 92.5 (200) |
| pitch+20 | sn2 | 71.0 (200) | 84.5 (200) | 87.5 (200) | 85.0 (200) | 94.5 (200) | 93.0 (200) | 96.0 (200) |
| pitch+20 | sn4 | 71.0 (200) | 81.5 (200) | 84.5 (200) | 76.0 (200) | 92.5 (200) | 93.5 (200) | 92.5 (200) |

**Comparisons with sensor-like errors (k = 2 and 4 pooled, both cameras)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| forward+robot vs forward | 800 | 64.6 | 83.8 | +19.1 [+14.1, +24.5] | 0.0001 | 0.0008 |
| fwd+rej+ref+robot vs fwd+rej+ref | 800 | 64.6 | 92.6 | +28.0 [+21.0, +35.2] | 0.0001 | 0.0008 |
| backward+robot vs backward | 800 | 73.0 | 90.4 | +17.4 [+11.5, +23.5] | 0.0001 | 0.0008 |
| backward+robot vs fwd+rej+ref+robot | 800 | 92.6 | 90.4 | -2.2 [-6.6, +2.5] | 0.384 | 0.384 |
| backward (no robot) vs fwd+rej+ref+robot | 800 | 92.6 | 73.0 | -19.6 [-26.6, -12.4] | 0.0001 | 0.0008 |
| backward+robot vs forward+robot | 800 | 83.8 | 90.4 | +6.6 [+1.5, +12.0] | 0.0162 | 0.0324 |
| backward+robot vs none | 800 | 65.0 | 90.4 | +25.4 [+17.4, +33.6] | 0.0001 | 0.0008 |
| fwd+rej+ref+robot vs none | 800 | 65.0 | 92.6 | +27.6 [+19.1, +36.6] | 0.0001 | 0.0008 |

**Comparisons with exact depth (both cameras)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| forward+robot vs forward | 400 | 78.5 | 86.2 | +7.8 [+3.0, +12.5] | 0.0047 | 0.0141 |
| fwd+rej+ref+robot vs fwd+rej+ref | 400 | 87.5 | 95.5 | +8.0 [+4.0, +12.2] | 0.0002 | 0.001 |
| backward+robot vs backward | 400 | 81.5 | 92.2 | +10.8 [+6.0, +16.0] | 0.0002 | 0.001 |
| backward+robot vs fwd+rej+ref+robot | 400 | 95.5 | 92.2 | -3.2 [-7.2, +0.8] | 0.162 | 0.162 |
| backward (no robot) vs fwd+rej+ref+robot | 400 | 95.5 | 81.5 | -14.0 [-20.0, -8.2] | 0.0001 | 0.0008 |
| backward+robot vs forward+robot | 400 | 86.2 | 92.2 | +6.0 [+2.0, +10.2] | 0.0102 | 0.0204 |
| backward+robot vs none | 400 | 65.0 | 92.2 | +27.2 [+19.5, +35.5] | 0.0001 | 0.0008 |
| fwd+rej+ref+robot vs none | 400 | 65.0 | 95.5 | +30.5 [+22.0, +39.2] | 0.0001 | 0.0008 |

## Episodes lost to errors (round-10 modes; LIBERO-Plus coverage is given by the episode counts above)

None.
