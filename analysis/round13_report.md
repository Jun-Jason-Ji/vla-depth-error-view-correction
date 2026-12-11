# Round 13: hardware check, zone attribution, consensus over depth captures

Round-13 source: ur5_vla_results_r13_20261211_150848.tar.gz
Older sources: ur5_vla_results_v100_20261209_070412.tar.gz, ur5_vla_results_v100pi05_20261209_213104.tar.gz, ur5_vla_results_20261207_163707.tar.gz

Plan fixed before the episodes ran (round13_plan.json, round13_SEAL.sha256). One camera (yaw +45°), initial states 0–4 used before: exploratory.

# pi05_libero

## H. Reference cells: V100 (this round) against A100


**yaw+45, paired by (suite, task, state); Holm over 6**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| base: V100 vs A100 | 200 | 76.0 | 74.0 | -2.0 [-7.5, +3.0] | 0.595 | 1 | [-6.5, +2.5] no |
| depth: V100 vs A100 | 200 | 80.0 | 78.0 | -2.0 [-7.5, +3.5] | 0.603 | 1 | [-6.5, +2.5] no |
| depth+dn1: V100 vs A100 | 200 | 53.5 | 58.5 | +5.0 [-2.0, +11.5] | 0.197 | 1 | [-0.5, +10.5] no |
| depth+rwo: V100 vs A100 | 200 | 91.0 | 90.0 | -1.0 [-5.5, +4.0] | 0.85 | 1 | [-5.0, +3.0] no |
| depth+dn1+rwo: V100 vs A100 | 200 | 86.5 | 86.0 | -0.5 [-5.0, +4.0] | 1 | 1 | [-4.5, +3.0] yes |
| depth+xgt: V100 vs A100 | 200 | 96.5 | 95.5 | -1.0 [-4.5, +2.0] | 0.777 | 1 | [-4.0, +2.0] yes |

**Reading (plan rule):** Not every difference lies within ±5 points (base, depth, depth+dn1, depth+rwo): round 12 F, C and S for pi0.5 are recomputed against the V100 reference cells below, and both versions are to be reported.

### Round 12 for pi0.5, recomputed with the V100 reference cells (yaw +45° reference cells replaced; pitch +20° unchanged)

## Cells (success %, episodes)

| camera | depth | none | forward (planar fill) | forward + inpaint | forward + backward fill | backward |
|---|---|---|---|---|---|---|
| yaw+45 | exact | 74.0 (200) | 78.0 (200) | 91.0 (200) | 88.0 (200) | 90.0 (200) |
| yaw+45 | dn1 | 74.0 (200) | 58.5 (200) | 88.5 (200) | 84.5 (200) | 86.0 (200) |
| yaw+45 | sn1 | 74.0 (200) | 69.5 (200) | - | - | 90.0 (200) |
| yaw+45 | sn2 | 74.0 (200) | 61.5 (200) | 89.5 (200) | 89.0 (200) | 88.0 (200) |
| pitch+20 | exact | 73.0 (200) | 89.5 (200) | 94.0 (200) | - | 94.5 (200) |
| pitch+20 | dn1 | 73.0 (200) | 87.0 (200) | 92.0 (200) | - | 94.0 (200) |
| pitch+20 | sn1 | 73.0 (200) | 88.0 (200) | - | - | 91.5 (200) |
| pitch+20 | sn2 | 73.0 (200) | 91.0 (200) | 94.0 (200) | - | 92.0 (200) |

**F. Fill of the forward warp, yaw +45° (primary; Holm over F1–F7)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| F1 forward+inpaint vs forward, 1% noise | 200 | 58.5 | 88.5 | +30.0 [+19.0, +41.0] | 0.0001 | 0.0007 |  |
| F2 backward vs forward+inpaint, 1% noise | 200 | 88.5 | 86.0 | -2.5 [-8.0, +3.0] | 0.48 | 1 | [-7.0, +2.0] no |
| F3 backward vs forward+backward fill, 1% noise | 200 | 84.5 | 86.0 | +1.5 [-4.0, +7.0] | 0.724 | 1 | [-3.0, +6.0] no |
| F4 1% noise vs exact, forward+inpaint | 200 | 91.0 | 88.5 | -2.5 [-8.5, +3.0] | 0.507 | 1 |  |
| F5 forward+inpaint vs forward, sensor k=2 | 200 | 61.5 | 89.5 | +28.0 [+18.5, +38.0] | 0.0001 | 0.0007 |  |
| F6 backward vs forward+inpaint, sensor k=2 | 200 | 89.5 | 88.0 | -1.5 [-6.5, +3.0] | 0.696 | 1 | [-5.5, +2.5] no |
| F7 backward vs forward+backward fill, sensor k=2 | 200 | 89.0 | 88.0 | -1.0 [-6.5, +4.0] | 0.859 | 1 | [-5.5, +3.5] no |

**Descriptive, yaw +45°**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| forward+inpaint vs forward, exact depth | 200 | 78.0 | 91.0 | +13.0 [+6.0, +21.0] | 0.0015 | 0.0075 |  |
| backward vs forward+inpaint, exact depth | 200 | 91.0 | 90.0 | -1.0 [-8.5, +5.5] | 0.904 | 1 |  |
| backward vs forward+backward fill, exact depth | 200 | 88.0 | 90.0 | +2.0 [-5.0, +8.0] | 0.68 | 1 |  |
| forward+inpaint vs none, 1% noise | 200 | 74.0 | 88.5 | +14.5 [+3.0, +26.5] | 0.0229 | 0.0687 |  |
| forward+inpaint vs none, sensor k=2 | 200 | 74.0 | 89.5 | +15.5 [+5.5, +27.0] | 0.0095 | 0.038 |  |

**Descriptive, pitch +20°**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| forward+inpaint vs forward, exact | 200 | 89.5 | 94.0 | +4.5 [+0.5, +8.5] | 0.0651 | 0.391 |  |
| forward+inpaint vs forward, 1% noise | 200 | 87.0 | 92.0 | +5.0 [+0.0, +10.0] | 0.0994 | 0.497 |  |
| forward+inpaint vs forward, sensor k=2 | 200 | 91.0 | 94.0 | +3.0 [-1.0, +7.0] | 0.243 | 0.974 |  |
| backward vs forward+inpaint, exact | 200 | 94.0 | 94.5 | +0.5 [-2.5, +3.5] | 1 | 1 |  |
| backward vs forward+inpaint, 1% noise | 200 | 92.0 | 94.0 | +2.0 [-4.0, +8.5] | 0.657 | 1 |  |
| backward vs forward+inpaint, sensor k=2 | 200 | 94.0 | 92.0 | -2.0 [-6.0, +1.5] | 0.466 | 1 |  |

**C. Area-matched control, yaw +45° (Holm over C1–C2)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| C1 area-matched true colour vs forward, 1% noise | 200 | 58.5 | 76.0 | +17.5 [+9.5, +26.0] | 0.0006 | 0.0006 |  |
| C2 oracle fill of the holes vs area-matched, 1% noise | 200 | 76.0 | 95.0 | +19.0 [+10.5, +28.0] | 0.0002 | 0.0004 |  |

**K. True view with 50% replaced by the planar fill, yaw+45**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| K1 scattered 50% vs true view | 200 | 95.5 | 58.5 | -37.0 [-48.0, -26.0] | 0.0001 | 0.0005 |  |
| K1 band 50% vs true view | 200 | 95.5 | 72.5 | -23.0 [-31.0, -15.0] | 0.0001 | 0.0005 |  |
| K2 scattered 50% vs scattered 40% | 200 | 72.5 | 58.5 | -14.0 [-23.0, -5.0] | 0.005 | 0.015 |  |
| band 50% vs band 40% | 200 | 79.0 | 72.5 | -6.5 [-13.0, -0.5] | 0.0701 | 0.0701 |  |
| scattered vs band, 50% | 200 | 72.5 | 58.5 | -14.0 [-24.5, -3.5] | 0.0186 | 0.0372 |  |

**K. True view with 50% replaced by the planar fill, pitch+20**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| K1 scattered 50% vs true view | 200 | 96.0 | 91.5 | -4.5 [-10.0, +0.0] | 0.144 | 0.433 |  |
| K1 band 50% vs true view | 200 | 96.0 | 79.5 | -16.5 [-25.0, -9.0] | 0.0001 | 0.0005 |  |
| K2 scattered 50% vs scattered 40% | 200 | 93.0 | 91.5 | -1.5 [-6.5, +2.5] | 0.692 | 1 |  |
| band 50% vs band 40% | 200 | 78.5 | 79.5 | +1.0 [-5.5, +7.0] | 0.88 | 1 |  |
| scattered vs band, 50% | 200 | 79.5 | 91.5 | +12.0 [+4.5, +20.0] | 0.0061 | 0.0244 |  |

**S. Sensor-like error at its fitted strength**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| S1 backward vs forward, sensor k=1 (both cameras) | 400 | 78.8 | 90.8 | +12.0 [+6.2, +18.2] | 0.0006 | 0.003 | [+7.0, +17.0] no |
| S2 backward vs none, sensor k=1 (both cameras) | 400 | 73.5 | 90.8 | +17.2 [+9.5, +26.0] | 0.0004 | 0.0024 |  |
| S3 forward k=1 vs forward exact, yaw+45 | 200 | 78.0 | 69.5 | -8.5 [-17.0, -0.5] | 0.068 | 0.272 |  |
| S3 forward k=1 vs forward exact, pitch+20 | 200 | 89.5 | 88.0 | -1.5 [-6.5, +3.5] | 0.707 | 1 |  |
| backward k=1 vs backward exact, yaw+45 | 200 | 90.0 | 90.0 | +0.0 [-6.5, +6.0] | 1 | 1 |  |
| backward k=1 vs backward exact, pitch+20 | 200 | 94.5 | 91.5 | -3.0 [-7.5, +1.0] | 0.284 | 0.853 |  |

## Episodes lost to errors (round-12 modes)

None.

## Z. Zone attribution (reference cells of this round, V100)

### Zones on `depth+dn1`

| zones with true colour | success % (episodes) |
|---|---|
| none (base cell) | 58.5 (200) |
| r | 89.5 (200) |
| o | 64.5 (200) |
| b | 86.5 (200) |
| ro | 89.0 (200) |
| rb | 96.0 (200) |
| ob | 90.5 (200) |
| all (true view) | 95.5 (200) |

**One zone correct against none (Holm over Z1–Z3)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| Z1 v(r) - v(none) | 200 | 58.5 | 89.5 | +31.0 [+20.5, +42.0] | 0.0001 | 0.0003 |
| Z2 v(o) - v(none) | 200 | 58.5 | 64.5 | +6.0 [-3.0, +15.5] | 0.252 | 0.252 |
| Z3 v(b) - v(none) | 200 | 58.5 | 86.5 | +28.0 [+17.5, +38.5] | 0.0001 | 0.0003 |

**Z4. Interactions** (gain of the first zone when the second is already correct, minus its gain alone; not Holm-corrected)

| pair | episodes | interaction (task-level 95%) | p |
|---|---|---|---|
| r given o | 200 | -6.5 [-16.5, +3.5] | 0.244 |
| r given b | 200 | -21.5 [-31.5, -12.0] | 0.0002 |
| o given b | 200 | -2.0 [-13.0, +8.5] | 0.794 |

**Shapley attribution** over 200 episodes with all 8 cells. Loss to recover v(all) − v(none) = +37.0 [+25.5, +49.0] points.

| zone | mean area | wrong-pixel share in zone | Shapley value, points (95%) | share of the loss (95%) | points per 1% of image area |
|---|---|---|---|---|---|
| robot | 0.103 | 0.707 | +17.7 [+11.1, +24.8] | 0.48 [0.36, 0.60] | +1.71 |
| objects of interest | 0.064 | 0.550 | +2.4 [-1.0, +6.0] | 0.07 [-0.03, 0.15] | +0.38 |
| rest | 0.833 | 0.420 | +16.9 [+11.2, +23.0] | 0.46 [0.36, 0.57] | +0.20 |

**Reading (plan rule):** Carries the loss (share interval above one third): robot, rest.

# openvla_oft

## Z. Zone attribution (base and true-view cells from the older sources)

### Zones on `depth+dn1`

| zones with true colour | success % (episodes) |
|---|---|
| none (base cell) | 51.0 (200) |
| r | 85.5 (200) |
| o | 56.0 (200) |
| b | 87.0 (200) |
| ro | 86.5 (200) |
| rb | 95.5 (200) |
| ob | 90.0 (200) |
| all (true view) | 98.5 (200) |

**One zone correct against none (Holm over Z1–Z3)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| Z1 v(r) - v(none) | 200 | 51.0 | 85.5 | +34.5 [+25.5, +44.0] | 0.0001 | 0.0003 |
| Z2 v(o) - v(none) | 200 | 51.0 | 56.0 | +5.0 [-2.5, +12.5] | 0.254 | 0.254 |
| Z3 v(b) - v(none) | 200 | 51.0 | 87.0 | +36.0 [+26.0, +46.5] | 0.0001 | 0.0003 |

**Z4. Interactions** (gain of the first zone when the second is already correct, minus its gain alone; not Holm-corrected)

| pair | episodes | interaction (task-level 95%) | p |
|---|---|---|---|
| r given o | 200 | -4.0 [-13.5, +6.0] | 0.498 |
| r given b | 200 | -26.0 [-35.0, -17.5] | 0.0001 |
| o given b | 200 | -2.0 [-11.0, +7.0] | 0.754 |

**Shapley attribution** over 200 episodes with all 8 cells. Loss to recover v(all) − v(none) = +47.5 [+36.5, +59.0] points.

| zone | mean area | wrong-pixel share in zone | Shapley value, points (95%) | share of the loss (95%) | points per 1% of image area |
|---|---|---|---|---|---|
| robot | 0.104 | 0.709 | +20.8 [+15.6, +26.8] | 0.44 [0.35, 0.54] | +2.00 |
| objects of interest | 0.064 | 0.551 | +3.3 [+0.2, +6.3] | 0.07 [0.01, 0.12] | +0.52 |
| rest | 0.832 | 0.420 | +23.3 [+16.5, +30.8] | 0.49 [0.41, 0.57] | +0.28 |

**Reading (plan rule):** Carries the loss (share interval above one third): robot, rest.

### Zones on `depth+dn1+xinp`

| zones with true colour | success % (episodes) |
|---|---|
| none (base cell) | 55.0 (200) |
| r | 88.5 (200) |
| o | 57.5 (200) |
| b | 94.0 (200) |
| ro | 92.0 (200) |
| rb | 97.5 (200) |
| ob | 96.0 (200) |
| all (true view) | 98.5 (200) |

**One zone correct against none (Holm over Z1–Z3)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| Z1 v(r) - v(none) | 200 | 55.0 | 88.5 | +33.5 [+21.5, +46.0] | 0.0001 | 0.0003 |
| Z2 v(o) - v(none) | 200 | 55.0 | 57.5 | +2.5 [-4.0, +9.5] | 0.566 | 0.566 |
| Z3 v(b) - v(none) | 200 | 55.0 | 94.0 | +39.0 [+28.0, +50.0] | 0.0001 | 0.0003 |

**Z4. Interactions** (gain of the first zone when the second is already correct, minus its gain alone; not Holm-corrected)

| pair | episodes | interaction (task-level 95%) | p |
|---|---|---|---|
| r given o | 200 | +1.0 [-7.0, +9.0] | 0.9 |
| r given b | 200 | -30.0 [-41.5, -18.5] | 0.0001 |
| o given b | 200 | -0.5 [-7.5, +6.5] | 1 |

**Shapley attribution** over 200 episodes with all 8 cells. Loss to recover v(all) − v(none) = +43.5 [+31.5, +55.5] points.

| zone | mean area | wrong-pixel share in zone | Shapley value, points (95%) | share of the loss (95%) | points per 1% of image area |
|---|---|---|---|---|---|
| robot | 0.104 | 0.640 | +18.3 [+12.7, +24.3] | 0.42 [0.35, 0.49] | +1.77 |
| objects of interest | 0.064 | 0.513 | +2.1 [-0.9, +5.2] | 0.05 [-0.02, 0.12] | +0.33 |
| rest | 0.833 | 0.312 | +23.1 [+16.6, +29.8] | 0.53 [0.46, 0.61] | +0.28 |

**Reading (plan rule):** Carries the loss (share interval above one third): robot, rest.

### Zones on `depth+dn1+rwo`

| zones with true colour | success % (episodes) |
|---|---|
| none (base cell) | 48.5 (200) |
| r | 89.0 (200) |
| o | 55.0 (200) |
| b | 82.0 (200) |
| ro | 97.0 (200) |
| rb | 96.5 (200) |
| ob | 90.0 (200) |
| all (true view) | 98.5 (200) |

**One zone correct against none (Holm over Z1–Z3)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| Z1 v(r) - v(none) | 200 | 48.5 | 89.0 | +40.5 [+28.5, +52.5] | 0.0001 | 0.0003 |
| Z2 v(o) - v(none) | 200 | 48.5 | 55.0 | +6.5 [+1.5, +12.0] | 0.0332 | 0.0332 |
| Z3 v(b) - v(none) | 200 | 48.5 | 82.0 | +33.5 [+23.0, +44.5] | 0.0001 | 0.0003 |

**Z4. Interactions** (gain of the first zone when the second is already correct, minus its gain alone; not Holm-corrected)

| pair | episodes | interaction (task-level 95%) | p |
|---|---|---|---|
| r given o | 200 | +1.5 [-3.5, +6.5] | 0.701 |
| r given b | 200 | -26.0 [-38.5, -14.0] | 0.0004 |
| o given b | 200 | +1.5 [-4.5, +7.5] | 0.757 |

**Shapley attribution** over 200 episodes with all 8 cells. Loss to recover v(all) − v(none) = +50.0 [+38.5, +62.0] points.

| zone | mean area | wrong-pixel share in zone | Shapley value, points (95%) | share of the loss (95%) | points per 1% of image area |
|---|---|---|---|---|---|
| robot | 0.105 | 0.627 | +25.8 [+18.7, +33.0] | 0.52 [0.44, 0.59] | +2.45 |
| objects of interest | 0.063 | 0.464 | +5.5 [+2.3, +9.2] | 0.11 [0.05, 0.18] | +0.87 |
| rest | 0.832 | 0.359 | +18.8 [+13.1, +24.7] | 0.38 [0.31, 0.44] | +0.23 |

**Reading (plan rule):** Carries the loss (share interval above one third): robot.

## K. Consensus over 3 depth captures (OpenVLA-OFT)

| base | single capture | depth fusion (xk3d) | action median (xk3a) |
|---|---|---|---|
| depth+dn1+xinp | 55.0 (200) | 64.0 (200) | 50.5 (200) |
| depth+dn1+rwo | 48.5 (200) | 49.5 (200) | 51.0 (200) |
| depth+sn2+xinp | 47.5 (200) | 49.0 (200) | 45.5 (200) |
| depth+sn2+rwo | 58.0 (200) | 61.0 (200) | 54.5 (200) |

**Pooled tests (Holm over K1–K3)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| K1 action median vs single, pooled over 4 bases | 800 | 52.2 | 50.4 | -1.9 [-4.4, +0.6] | 0.174 | 0.174 |
| K2 action median vs depth fusion, pooled over 4 bases | 800 | 55.9 | 50.4 | -5.5 [-8.5, -2.6] | 0.0013 | 0.0039 |
| K3 depth fusion vs single, pooled over 4 bases | 800 | 52.2 | 55.9 | +3.6 [+1.0, +6.4] | 0.019 | 0.038 |

**Each base (descriptive; Holm over the 12 shown for reference)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| K1 depth+dn1+xinp | 200 | 55.0 | 50.5 | -4.5 [-10.0, +1.0] | 0.174 | 1 |
| K1 depth+dn1+rwo | 200 | 48.5 | 51.0 | +2.5 [-0.5, +5.5] | 0.229 | 1 |
| K1 depth+sn2+xinp | 200 | 47.5 | 45.5 | -2.0 [-6.0, +2.5] | 0.504 | 1 |
| K1 depth+sn2+rwo | 200 | 58.0 | 54.5 | -3.5 [-8.0, +1.0] | 0.187 | 1 |
| K2 depth+dn1+xinp | 200 | 64.0 | 50.5 | -13.5 [-20.5, -7.0] | 0.0006 | 0.0072 |
| K2 depth+dn1+rwo | 200 | 49.5 | 51.0 | +1.5 [-4.0, +7.0] | 0.72 | 1 |
| K2 depth+sn2+xinp | 200 | 49.0 | 45.5 | -3.5 [-7.0, +0.5] | 0.145 | 1 |
| K2 depth+sn2+rwo | 200 | 61.0 | 54.5 | -6.5 [-13.0, -1.0] | 0.0552 | 0.552 |
| K3 depth+dn1+xinp | 200 | 55.0 | 64.0 | +9.0 [+2.0, +16.5] | 0.0226 | 0.249 |
| K3 depth+dn1+rwo | 200 | 48.5 | 49.5 | +1.0 [-4.0, +6.0] | 0.845 | 1 |
| K3 depth+sn2+xinp | 200 | 47.5 | 49.0 | +1.5 [-2.5, +5.5] | 0.633 | 1 |
| K3 depth+sn2+rwo | 200 | 58.0 | 61.0 | +3.0 [-2.0, +8.5] | 0.356 | 1 |

**Reading (plan rule):** K3 is positive and K2 is not: the gain comes from the extra depth data; plain depth fusion is the recommendation.

**Descriptive: member disagreement (k_dis) in the action-median cells, by outcome**

| base | episodes | k_dis, success | k_dis, failure | AUROC for failure | share of queries with split gripper sign |
|---|---|---|---|---|---|
| depth+dn1+xinp | 200 | 0.0427 | 0.0599 | 0.862 | 0.109 |
| depth+dn1+rwo | 200 | 0.0359 | 0.0537 | 0.900 | 0.106 |
| depth+sn2+xinp | 200 | 0.0457 | 0.0695 | 0.917 | 0.113 |
| depth+sn2+rwo | 200 | 0.0356 | 0.0600 | 0.943 | 0.109 |
| all | 800 | 0.0398 | 0.0610 | 0.895 | - |

Not tested. One earlier study found action disagreement a weak failure signal for OpenVLA (arXiv 2606.29699; known from a search summary only).

Fused depth (xk3d): depth+dn1+xinp: unmeasured share 0.0000, median relative depth error 0.0045; depth+dn1+rwo: unmeasured share 0.0000, median relative depth error 0.0045; depth+sn2+xinp: unmeasured share 0.0516, median relative depth error 0.0026; depth+sn2+rwo: unmeasured share 0.0518, median relative depth error 0.0026

## Episodes lost to errors (round-13 source)

None.
