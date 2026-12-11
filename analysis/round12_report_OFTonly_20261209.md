# Round 12: fill of the forward warp, and three controls (initial states 0–4)

Sources: ur5_vla_results_v100_20261209_070412.tar.gz

Plan fixed before the episodes ran (round12_plan.json, round12_SEAL.sha256). Two cameras, initial states used before: exploratory in scope.

# openvla_oft

## Cells (success %, episodes)

| camera | depth | none | forward (planar fill) | forward + inpaint | forward + backward fill | backward |
|---|---|---|---|---|---|---|
| yaw+45 | exact | 59.0 (200) | 72.5 (200) | 80.0 (200) | 80.0 (200) | 70.0 (200) |
| yaw+45 | dn1 | 59.0 (200) | 51.0 (200) | 55.0 (200) | 55.0 (200) | 48.5 (200) |
| yaw+45 | sn1 | 59.0 (200) | 58.0 (200) | - | - | 67.5 (200) |
| yaw+45 | sn2 | 59.0 (200) | 51.5 (200) | 47.5 (200) | 56.0 (200) | 58.0 (200) |
| pitch+20 | exact | 71.0 (200) | 84.5 (200) | 90.0 (200) | - | 93.0 (200) |
| pitch+20 | dn1 | 71.0 (200) | 84.0 (200) | 87.0 (200) | - | 93.5 (200) |
| pitch+20 | sn1 | 71.0 (200) | 82.0 (200) | - | - | 91.0 (200) |
| pitch+20 | sn2 | 71.0 (200) | 84.5 (200) | 91.5 (200) | - | 93.0 (200) |

**F. Fill of the forward warp, yaw +45° (primary; Holm over F1–F7)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| F1 forward+inpaint vs forward, 1% noise | 200 | 51.0 | 55.0 | +4.0 [-5.5, +13.5] | 0.487 | 1 |  |
| F2 backward vs forward+inpaint, 1% noise | 200 | 55.0 | 48.5 | -6.5 [-15.0, +2.0] | 0.186 | 0.745 | [-13.5, +0.5] no |
| F3 backward vs forward+backward fill, 1% noise | 200 | 55.0 | 48.5 | -6.5 [-13.5, +0.0] | 0.0878 | 0.439 | [-12.0, -1.0] no |
| F4 1% noise vs exact, forward+inpaint | 200 | 80.0 | 55.0 | -25.0 [-35.5, -15.5] | 0.0002 | 0.0014 |  |
| F5 forward+inpaint vs forward, sensor k=2 | 200 | 51.5 | 47.5 | -4.0 [-13.0, +4.5] | 0.441 | 1 |  |
| F6 backward vs forward+inpaint, sensor k=2 | 200 | 47.5 | 58.0 | +10.5 [+1.5, +20.0] | 0.0433 | 0.26 | [+3.0, +18.0] no |
| F7 backward vs forward+backward fill, sensor k=2 | 200 | 56.0 | 58.0 | +2.0 [-4.5, +8.5] | 0.66 | 1 | [-3.5, +7.5] no |

**Descriptive, yaw +45°**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| forward+inpaint vs forward, exact depth | 200 | 72.5 | 80.0 | +7.5 [-1.0, +16.5] | 0.121 | 0.364 |  |
| backward vs forward+inpaint, exact depth | 200 | 80.0 | 70.0 | -10.0 [-18.5, -1.5] | 0.0365 | 0.146 |  |
| backward vs forward+backward fill, exact depth | 200 | 80.0 | 70.0 | -10.0 [-17.0, -3.0] | 0.0108 | 0.054 |  |
| forward+inpaint vs none, 1% noise | 200 | 59.0 | 55.0 | -4.0 [-19.5, +11.0] | 0.662 | 0.662 |  |
| forward+inpaint vs none, sensor k=2 | 200 | 59.0 | 47.5 | -11.5 [-26.0, +3.0] | 0.139 | 0.364 |  |

**Descriptive, pitch +20°**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| forward+inpaint vs forward, exact | 200 | 84.5 | 90.0 | +5.5 [-1.5, +12.5] | 0.183 | 0.733 |  |
| forward+inpaint vs forward, 1% noise | 200 | 84.0 | 87.0 | +3.0 [-3.0, +9.5] | 0.436 | 0.883 |  |
| forward+inpaint vs forward, sensor k=2 | 200 | 84.5 | 91.5 | +7.0 [+1.0, +13.5] | 0.0489 | 0.262 |  |
| backward vs forward+inpaint, exact | 200 | 90.0 | 93.0 | +3.0 [-1.5, +7.5] | 0.294 | 0.883 |  |
| backward vs forward+inpaint, 1% noise | 200 | 87.0 | 93.5 | +6.5 [+1.0, +12.5] | 0.0437 | 0.262 |  |
| backward vs forward+inpaint, sensor k=2 | 200 | 91.5 | 93.0 | +1.5 [-1.0, +4.5] | 0.506 | 0.883 |  |

**C. Area-matched control, yaw +45° (Holm over C1–C2)**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| C1 area-matched true colour vs forward, 1% noise | 200 | 51.0 | 80.5 | +29.5 [+20.5, +38.5] | 0.0001 | 0.0002 |  |
| C2 oracle fill of the holes vs area-matched, 1% noise | 200 | 80.5 | 94.5 | +14.0 [+5.5, +23.5] | 0.003 | 0.003 |  |

**K. True view with 50% replaced by the planar fill, yaw+45**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| K1 scattered 50% vs true view | 200 | 98.5 | 44.5 | -54.0 [-65.0, -42.5] | 0.0001 | 0.0005 |  |
| K1 band 50% vs true view | 200 | 98.5 | 57.5 | -41.0 [-49.5, -32.5] | 0.0001 | 0.0005 |  |
| K2 scattered 50% vs scattered 40% | 200 | 61.0 | 44.5 | -16.5 [-23.5, -9.5] | 0.0003 | 0.0009 |  |
| band 50% vs band 40% | 200 | 60.5 | 57.5 | -3.0 [-9.5, +3.5] | 0.46 | 0.46 |  |
| scattered vs band, 50% | 200 | 57.5 | 44.5 | -13.0 [-25.5, -0.5] | 0.0692 | 0.138 |  |

**K. True view with 50% replaced by the planar fill, pitch+20**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| K1 scattered 50% vs true view | 200 | 98.5 | 83.5 | -15.0 [-24.5, -7.0] | 0.0003 | 0.0015 |  |
| K1 band 50% vs true view | 200 | 98.5 | 83.5 | -15.0 [-23.0, -8.0] | 0.0004 | 0.0016 |  |
| K2 scattered 50% vs scattered 40% | 200 | 88.0 | 83.5 | -4.5 [-9.0, +0.0] | 0.0949 | 0.285 |  |
| band 50% vs band 40% | 200 | 83.5 | 83.5 | +0.0 [-5.5, +6.0] | 1 | 1 |  |
| scattered vs band, 50% | 200 | 83.5 | 83.5 | +0.0 [-8.5, +7.5] | 1 | 1 |  |

**S. Sensor-like error at its fitted strength**

| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |
|---|---|---|---|---|---|---|---|
| S1 backward vs forward, sensor k=1 (both cameras) | 400 | 70.0 | 79.2 | +9.2 [+4.0, +14.5] | 0.002 | 0.012 | [+5.0, +13.8] no |
| S2 backward vs none, sensor k=1 (both cameras) | 400 | 65.0 | 79.2 | +14.2 [+4.8, +23.8] | 0.0087 | 0.0348 |  |
| S3 forward k=1 vs forward exact, yaw+45 | 200 | 72.5 | 58.0 | -14.5 [-24.0, -6.0] | 0.003 | 0.015 |  |
| S3 forward k=1 vs forward exact, pitch+20 | 200 | 84.5 | 82.0 | -2.5 [-8.5, +2.5] | 0.52 | 1 |  |
| backward k=1 vs backward exact, yaw+45 | 200 | 70.0 | 67.5 | -2.5 [-9.5, +5.0] | 0.612 | 1 |  |
| backward k=1 vs backward exact, pitch+20 | 200 | 93.0 | 91.0 | -2.0 [-4.5, +0.0] | 0.218 | 0.653 |  |

## Episodes lost to errors (round-12 modes)

None.

