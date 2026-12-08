# Round 11: controlled test of the mechanism (initial states 0–4)

Sources: ur5_vla_results_20261207_163707.tar.gz, ur5_vla_results_v100_20261207_103103.tar.gz

Plan fixed before the episodes ran (round11_plan.json). Two cameras: exploratory in scope. The OpenVLA-OFT run was added on 2026-12-06, before any round-11 episode of either policy had been analysed.

# pi05_libero

## A. Same missing mask, different fill (forward warp)

“oracle fill”: every pixel the forward warp leaves to the planar fill gets the true training-view colour; “robot only” / “background only”: only those pixels that do / do not show the moving robot.

| camera | depth | none | forward | oracle fill | robot only | background only | backward (recorded earlier) | unfilled share | of it robot |
|---|---|---|---|---|---|---|---|---|---|
| yaw+45 | exact | 76.0 (200) | 80.0 (200) | 95.5 (200) | 85.5 (200) | 93.0 (200) | 91.0 (200) | 42.1% | 2.3% |
| yaw+45 | dn1 | 76.0 (200) | 53.5 (200) | 95.0 (200) | 75.0 (200) | 87.0 (200) | 86.5 (200) | 49.6% | 2.8% |
| yaw+45 | dn3 | 76.0 (200) | 46.0 (200) | 80.5 (200) | - | - | 78.0 (200) | 49.4% | 2.8% |
| pitch+20 | exact | 73.0 (200) | 89.5 (200) | 93.5 (200) | 91.0 (200) | 96.0 (200) | 94.5 (200) | 30.3% | 2.5% |
| pitch+20 | dn1 | 73.0 (200) | 87.0 (200) | 96.0 (200) | 86.5 (200) | 96.0 (200) | 94.0 (200) | 37.8% | 3.5% |
| pitch+20 | dn3 | 73.0 (200) | 86.5 (200) | 96.0 (200) | - | - | 94.0 (200) | 39.1% | 3.7% |

**Comparisons at yaw+45 (primary)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| A1 oracle fill vs forward, 1% noise | 200 | 53.5 | 95.0 | +41.5 [+31.5, +52.0] | 0.0001 | 0.0011 |
| A2 1% noise vs exact, both with oracle fill | 200 | 95.5 | 95.0 | -0.5 [-5.0, +3.0] | 1 | 1 |
| A3 oracle fill vs forward, exact depth | 200 | 80.0 | 95.5 | +15.5 [+8.0, +23.5] | 0.0005 | 0.0035 |
| A4r robot-only fill vs forward, 1% noise | 200 | 53.5 | 75.0 | +21.5 [+12.5, +30.5] | 0.0003 | 0.0024 |
| A4b background-only fill vs forward, 1% noise | 200 | 53.5 | 87.0 | +33.5 [+24.5, +42.5] | 0.0001 | 0.0011 |
| A5 oracle fill vs forward, 3% noise | 200 | 46.0 | 80.5 | +34.5 [+21.5, +47.0] | 0.0002 | 0.0018 |
| robot-only fill vs forward, exact depth | 200 | 80.0 | 85.5 | +5.5 [-1.0, +12.5] | 0.173 | 0.347 |
| background-only fill vs forward, exact depth | 200 | 80.0 | 93.0 | +13.0 [+7.0, +20.0] | 0.0006 | 0.0036 |
| oracle fill (1% noise) vs forward with exact depth | 200 | 80.0 | 95.0 | +15.0 [+7.5, +23.5] | 0.0009 | 0.0045 |
| oracle fill (exact) vs none | 200 | 76.0 | 95.5 | +19.5 [+8.5, +31.5] | 0.0023 | 0.0092 |
| oracle fill (1% noise) vs backward (1% noise) | 200 | 86.5 | 95.0 | +8.5 [+2.5, +15.5] | 0.0146 | 0.0438 |

**Comparisons at pitch+20 (descriptive: 1% noise costs little here)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| A1 oracle fill vs forward, 1% noise | 200 | 87.0 | 96.0 | +9.0 [+2.5, +16.5] | 0.0221 | 0.199 |
| A2 1% noise vs exact, both with oracle fill | 200 | 93.5 | 96.0 | +2.5 [-1.5, +6.5] | 0.346 | 1 |
| A3 oracle fill vs forward, exact depth | 200 | 89.5 | 93.5 | +4.0 [-0.5, +9.0] | 0.17 | 0.849 |
| A4r robot-only fill vs forward, 1% noise | 200 | 87.0 | 86.5 | -0.5 [-4.5, +4.0] | 1 | 1 |
| A4b background-only fill vs forward, 1% noise | 200 | 87.0 | 96.0 | +9.0 [+3.0, +16.0] | 0.0164 | 0.164 |
| A5 oracle fill vs forward, 3% noise | 200 | 86.5 | 96.0 | +9.5 [+2.0, +18.0] | 0.0308 | 0.246 |
| robot-only fill vs forward, exact depth | 200 | 89.5 | 91.0 | +1.5 [-3.5, +6.5] | 0.702 | 1 |
| background-only fill vs forward, exact depth | 200 | 89.5 | 96.0 | +6.5 [+0.0, +14.0] | 0.108 | 0.646 |
| oracle fill (1% noise) vs forward with exact depth | 200 | 89.5 | 96.0 | +6.5 [+1.0, +13.0] | 0.067 | 0.469 |
| oracle fill (exact) vs none | 200 | 73.0 | 93.5 | +20.5 [+12.0, +30.0] | 0.0003 | 0.0033 |
| oracle fill (1% noise) vs backward (1% noise) | 200 | 94.0 | 96.0 | +2.0 [-2.0, +6.0] | 0.485 | 1 |

## B. Controlled missing area on the true training view

K% of the pixels of the true training view are replaced by the planar fill: scattered (new draw every frame) or one vertical band (position fixed per episode). “wrong”: share of the image whose replaced pixel differs visibly from the true one.

| camera | true view | scattered 10% | scattered 25% | scattered 40% | band 10% | band 25% | band 40% |
|---|---|---|---|---|---|---|---|
| yaw+45 | 96.5 (200) | 96.0 (200), wrong 5.3% | 97.0 (200), wrong 13.3% | 72.5 (200), wrong 21.2% | 96.5 (200), wrong 5.4% | 91.0 (200), wrong 13.1% | 79.0 (200), wrong 20.7% |
| pitch+20 | 96.0 (200) | 97.0 (200), wrong 5.6% | 96.0 (200), wrong 13.9% | 93.0 (200), wrong 22.2% | 95.5 (200), wrong 5.6% | 88.0 (200), wrong 14.0% | 78.5 (200), wrong 22.6% |

**Comparisons at yaw+45**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| scattered 10% vs true view | 200 | 96.5 | 96.0 | -0.5 [-3.0, +2.0] | 1 | 1 |
| scattered 25% vs true view | 200 | 96.5 | 97.0 | +0.5 [-2.0, +3.0] | 1 | 1 |
| scattered 40% vs true view | 200 | 96.5 | 72.5 | -24.0 [-34.0, -15.0] | 0.0001 | 0.0011 |
| band 10% vs true view | 200 | 96.5 | 96.5 | +0.0 [-3.5, +3.5] | 1 | 1 |
| band 25% vs true view | 200 | 96.5 | 91.0 | -5.5 [-10.0, -1.5] | 0.0284 | 0.199 |
| band 40% vs true view | 200 | 96.5 | 79.0 | -17.5 [-24.0, -12.0] | 0.0001 | 0.0011 |
| B2 scattered vs band, 10% | 200 | 96.5 | 96.0 | -0.5 [-5.0, +3.5] | 1 | 1 |
| B2 scattered vs band, 25% | 200 | 91.0 | 97.0 | +6.0 [+2.0, +11.0] | 0.0162 | 0.13 |
| B2 scattered vs band, 40% | 200 | 79.0 | 72.5 | -6.5 [-17.0, +3.0] | 0.272 | 1 |
| B2 scattered vs band, pooled over K | 600 | 88.8 | 88.5 | -0.3 [-4.7, +4.2] | 0.942 | 1 |
| true view at the displaced camera vs none | 200 | 76.0 | 96.5 | +20.5 [+11.0, +31.0] | 0.0001 | 0.0011 |

**Comparisons at pitch+20**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| scattered 10% vs true view | 200 | 96.0 | 97.0 | +1.0 [-2.0, +4.0] | 0.767 | 1 |
| scattered 25% vs true view | 200 | 96.0 | 96.0 | +0.0 [-3.5, +3.5] | 1 | 1 |
| scattered 40% vs true view | 200 | 96.0 | 93.0 | -3.0 [-8.0, +1.5] | 0.314 | 1 |
| band 10% vs true view | 200 | 96.0 | 95.5 | -0.5 [-4.0, +2.5] | 1 | 1 |
| band 25% vs true view | 200 | 96.0 | 88.0 | -8.0 [-13.0, -3.5] | 0.0046 | 0.0276 |
| band 40% vs true view | 200 | 96.0 | 78.5 | -17.5 [-24.5, -10.5] | 0.0001 | 0.0011 |
| B2 scattered vs band, 10% | 200 | 95.5 | 97.0 | +1.5 [-2.5, +5.5] | 0.616 | 1 |
| B2 scattered vs band, 25% | 200 | 88.0 | 96.0 | +8.0 [+4.0, +12.5] | 0.0026 | 0.0182 |
| B2 scattered vs band, 40% | 200 | 78.5 | 93.0 | +14.5 [+8.0, +21.0] | 0.0003 | 0.0024 |
| B2 scattered vs band, pooled over K | 600 | 87.3 | 95.3 | +8.0 [+4.5, +11.7] | 0.0002 | 0.0018 |
| true view at the displaced camera vs none | 200 | 73.0 | 96.0 | +23.0 [+14.0, +32.5] | 0.0001 | 0.0011 |

Unmoved camera, no correction (recorded earlier): 96.5 (200).

## Episodes lost to errors (round-11 modes)

{"pi05_libero+depth+dn1+xog": 98}

# openvla_oft

## A. Same missing mask, different fill (forward warp)

“oracle fill”: every pixel the forward warp leaves to the planar fill gets the true training-view colour; “robot only” / “background only”: only those pixels that do / do not show the moving robot.

| camera | depth | none | forward | oracle fill | robot only | background only | backward (recorded earlier) | unfilled share | of it robot |
|---|---|---|---|---|---|---|---|---|---|
| yaw+45 | exact | 59.0 (200) | 72.5 (200) | 96.5 (200) | 77.5 (200) | 95.5 (200) | 70.0 (200) | 42.0% | 2.2% |
| yaw+45 | dn1 | 59.0 (200) | 51.0 (200) | 94.5 (200) | 65.0 (200) | 87.5 (200) | 48.5 (200) | 49.5% | 2.9% |
| yaw+45 | dn3 | 59.0 (200) | 37.5 (200) | 75.0 (200) | - | - | 37.5 (200) | 49.4% | 2.9% |
| pitch+20 | exact | 71.0 (200) | 84.5 (200) | 97.0 (200) | 88.5 (200) | 97.0 (200) | 93.0 (200) | 30.2% | 2.4% |
| pitch+20 | dn1 | 71.0 (200) | 84.0 (200) | 95.5 (200) | 87.0 (200) | 97.0 (200) | 93.5 (200) | 37.8% | 3.4% |
| pitch+20 | dn3 | 71.0 (200) | 83.0 (200) | 93.0 (200) | - | - | 94.5 (200) | 39.1% | 3.7% |

**Comparisons at yaw+45 (primary)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| A1 oracle fill vs forward, 1% noise | 200 | 51.0 | 94.5 | +43.5 [+32.5, +54.5] | 0.0001 | 0.0011 |
| A2 1% noise vs exact, both with oracle fill | 200 | 96.5 | 94.5 | -2.0 [-6.5, +1.5] | 0.52 | 0.52 |
| A3 oracle fill vs forward, exact depth | 200 | 72.5 | 96.5 | +24.0 [+14.5, +34.0] | 0.0001 | 0.0011 |
| A4r robot-only fill vs forward, 1% noise | 200 | 51.0 | 65.0 | +14.0 [+8.0, +20.0] | 0.0001 | 0.0011 |
| A4b background-only fill vs forward, 1% noise | 200 | 51.0 | 87.5 | +36.5 [+25.5, +47.5] | 0.0001 | 0.0011 |
| A5 oracle fill vs forward, 3% noise | 200 | 37.5 | 75.0 | +37.5 [+26.0, +48.5] | 0.0001 | 0.0011 |
| robot-only fill vs forward, exact depth | 200 | 72.5 | 77.5 | +5.0 [-2.0, +12.5] | 0.249 | 0.499 |
| background-only fill vs forward, exact depth | 200 | 72.5 | 95.5 | +23.0 [+13.5, +33.5] | 0.0001 | 0.0011 |
| oracle fill (1% noise) vs forward with exact depth | 200 | 72.5 | 94.5 | +22.0 [+13.0, +31.5] | 0.0001 | 0.0011 |
| oracle fill (exact) vs none | 200 | 59.0 | 96.5 | +37.5 [+25.0, +50.0] | 0.0001 | 0.0011 |
| oracle fill (1% noise) vs backward (1% noise) | 200 | 48.5 | 94.5 | +46.0 [+35.0, +57.0] | 0.0001 | 0.0011 |

**Comparisons at pitch+20 (descriptive: 1% noise costs little here)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| A1 oracle fill vs forward, 1% noise | 200 | 84.0 | 95.5 | +11.5 [+4.0, +20.0] | 0.0071 | 0.0426 |
| A2 1% noise vs exact, both with oracle fill | 200 | 97.0 | 95.5 | -1.5 [-4.5, +1.0] | 0.529 | 1 |
| A3 oracle fill vs forward, exact depth | 200 | 84.5 | 97.0 | +12.5 [+7.0, +18.5] | 0.0002 | 0.0018 |
| A4r robot-only fill vs forward, 1% noise | 200 | 84.0 | 87.0 | +3.0 [-2.5, +8.5] | 0.398 | 1 |
| A4b background-only fill vs forward, 1% noise | 200 | 84.0 | 97.0 | +13.0 [+5.5, +21.5] | 0.0019 | 0.0133 |
| A5 oracle fill vs forward, 3% noise | 200 | 83.0 | 93.0 | +10.0 [+2.5, +18.5] | 0.0231 | 0.115 |
| robot-only fill vs forward, exact depth | 200 | 84.5 | 88.5 | +4.0 [-1.0, +9.5] | 0.21 | 0.84 |
| background-only fill vs forward, exact depth | 200 | 84.5 | 97.0 | +12.5 [+6.5, +19.5] | 0.0001 | 0.0011 |
| oracle fill (1% noise) vs forward with exact depth | 200 | 84.5 | 95.5 | +11.0 [+5.5, +17.5] | 0.0002 | 0.0018 |
| oracle fill (exact) vs none | 200 | 71.0 | 97.0 | +26.0 [+17.5, +34.5] | 0.0001 | 0.0011 |
| oracle fill (1% noise) vs backward (1% noise) | 200 | 93.5 | 95.5 | +2.0 [-2.5, +6.5] | 0.542 | 1 |

## B. Controlled missing area on the true training view

K% of the pixels of the true training view are replaced by the planar fill: scattered (new draw every frame) or one vertical band (position fixed per episode). “wrong”: share of the image whose replaced pixel differs visibly from the true one.

| camera | true view | scattered 10% | scattered 25% | scattered 40% | band 10% | band 25% | band 40% |
|---|---|---|---|---|---|---|---|
| yaw+45 | 98.5 (200) | 99.5 (200), wrong 5.3% | 96.0 (200), wrong 13.3% | 61.0 (200), wrong 21.4% | 93.0 (200), wrong 5.5% | 82.5 (200), wrong 13.2% | 60.5 (200), wrong 20.9% |
| pitch+20 | 98.5 (200) | 99.0 (200), wrong 5.6% | 96.5 (200), wrong 13.9% | 88.0 (200), wrong 22.2% | 96.5 (200), wrong 5.6% | 92.0 (200), wrong 14.0% | 83.5 (200), wrong 22.5% |

**Comparisons at yaw+45**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| scattered 10% vs true view | 200 | 98.5 | 99.5 | +1.0 [-1.0, +3.0] | 0.623 | 1 |
| scattered 25% vs true view | 200 | 98.5 | 96.0 | -2.5 [-7.0, +1.0] | 0.368 | 1 |
| scattered 40% vs true view | 200 | 98.5 | 61.0 | -37.5 [-48.0, -27.5] | 0.0001 | 0.0011 |
| band 10% vs true view | 200 | 98.5 | 93.0 | -5.5 [-10.5, -1.0] | 0.0477 | 0.191 |
| band 25% vs true view | 200 | 98.5 | 82.5 | -16.0 [-23.0, -9.5] | 0.0001 | 0.0011 |
| band 40% vs true view | 200 | 98.5 | 60.5 | -38.0 [-47.0, -29.0] | 0.0001 | 0.0011 |
| B2 scattered vs band, 10% | 200 | 93.0 | 99.5 | +6.5 [+2.0, +11.5] | 0.0119 | 0.0714 |
| B2 scattered vs band, 25% | 200 | 82.5 | 96.0 | +13.5 [+7.5, +20.0] | 0.0001 | 0.0011 |
| B2 scattered vs band, 40% | 200 | 60.5 | 61.0 | +0.5 [-10.5, +11.5] | 1 | 1 |
| B2 scattered vs band, pooled over K | 600 | 78.7 | 85.5 | +6.8 [+2.0, +11.8] | 0.014 | 0.0714 |
| true view at the displaced camera vs none | 200 | 59.0 | 98.5 | +39.5 [+27.5, +52.0] | 0.0001 | 0.0011 |

**Comparisons at pitch+20**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |
|---|---|---|---|---|---|---|
| scattered 10% vs true view | 200 | 98.5 | 99.0 | +0.5 [-1.0, +2.0] | 1 | 1 |
| scattered 25% vs true view | 200 | 98.5 | 96.5 | -2.0 [-4.5, +0.5] | 0.29 | 0.727 |
| scattered 40% vs true view | 200 | 98.5 | 88.0 | -10.5 [-18.0, -4.5] | 0.0031 | 0.0248 |
| band 10% vs true view | 200 | 98.5 | 96.5 | -2.0 [-4.0, -0.5] | 0.133 | 0.533 |
| band 25% vs true view | 200 | 98.5 | 92.0 | -6.5 [-10.0, -3.0] | 0.0017 | 0.0153 |
| band 40% vs true view | 200 | 98.5 | 83.5 | -15.0 [-23.0, -8.0] | 0.0002 | 0.002 |
| B2 scattered vs band, 10% | 200 | 96.5 | 99.0 | +2.5 [+0.5, +4.5] | 0.0661 | 0.397 |
| B2 scattered vs band, 25% | 200 | 92.0 | 96.5 | +4.5 [+0.0, +9.0] | 0.0778 | 0.397 |
| B2 scattered vs band, 40% | 200 | 83.5 | 88.0 | +4.5 [-1.5, +11.0] | 0.242 | 0.727 |
| B2 scattered vs band, pooled over K | 600 | 90.7 | 94.5 | +3.8 [+0.8, +7.0] | 0.0234 | 0.164 |
| true view at the displaced camera vs none | 200 | 71.0 | 98.5 | +27.5 [+18.5, +37.0] | 0.0001 | 0.0011 |

Unmoved camera, no correction (recorded earlier): 98.0 (200).

## Episodes lost to errors (round-11 modes)

None.

