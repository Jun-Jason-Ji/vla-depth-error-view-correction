# OFT yaw+60 counterfactual diagnosis (open loop, ground-truth-driven rollouts, 4-bit OFT)

## dev (mean over inference points; lower = closer to the ground-truth-view action)

| camera | suite | tasks | points | base | old | rwo | rwo_gt_have | rwo_gt_crack | rwo_gt_plane | rwo_gt_occ | old_gt_hole | rwo − old, task-level 95% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| yaw+60 | libero_object | 10 | 150 | 0.046 | 0.048 | 0.048 | 0.024 | 0.037 | 0.042 | 0.044 | 0.019 | +0.0005 [-0.0013, +0.0022] |
| yaw+60 | libero_spatial | 10 | 128 | 0.078 | 0.060 | 0.060 | 0.034 | 0.052 | 0.052 | 0.058 | 0.035 | -0.0006 [-0.0061, +0.0040] |
| yaw+60 | all | 20 | 278 | 0.061 | 0.054 | 0.053 | 0.028 | 0.044 | 0.047 | 0.050 | 0.026 | -0.0001 [-0.0030, +0.0024] |
| pitch+20 | libero_object | 5 | 75 | 0.038 | 0.023 | 0.018 | 0.016 | 0.014 | 0.018 | 0.015 | 0.009 | -0.0049 [-0.0077, -0.0024] |
| pitch+20 | libero_spatial | 5 | 62 | 0.053 | 0.035 | 0.032 | 0.025 | 0.028 | 0.031 | 0.028 | 0.020 | -0.0039 [-0.0049, -0.0028] |
| pitch+20 | all | 10 | 137 | 0.045 | 0.028 | 0.024 | 0.020 | 0.021 | 0.024 | 0.021 | 0.014 | -0.0044 [-0.0060, -0.0030] |

## dev_xyz (mean over inference points; lower = closer to the ground-truth-view action)

| camera | suite | tasks | points | base | old | rwo | rwo_gt_have | rwo_gt_crack | rwo_gt_plane | rwo_gt_occ | old_gt_hole | rwo − old, task-level 95% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| yaw+60 | libero_object | 10 | 150 | 0.082 | 0.084 | 0.085 | 0.041 | 0.064 | 0.073 | 0.077 | 0.032 | +0.0012 [-0.0024, +0.0049] |
| yaw+60 | libero_spatial | 10 | 128 | 0.132 | 0.104 | 0.101 | 0.056 | 0.089 | 0.088 | 0.098 | 0.058 | -0.0021 [-0.0124, +0.0061] |
| yaw+60 | all | 20 | 278 | 0.105 | 0.093 | 0.092 | 0.048 | 0.075 | 0.080 | 0.087 | 0.044 | -0.0005 [-0.0062, +0.0042] |
| pitch+20 | libero_object | 5 | 75 | 0.069 | 0.040 | 0.031 | 0.029 | 0.025 | 0.032 | 0.026 | 0.016 | -0.0087 [-0.0142, -0.0042] |
| pitch+20 | libero_spatial | 5 | 62 | 0.091 | 0.060 | 0.053 | 0.043 | 0.048 | 0.051 | 0.046 | 0.031 | -0.0073 [-0.0095, -0.0051] |
| pitch+20 | all | 10 | 137 | 0.079 | 0.049 | 0.041 | 0.035 | 0.035 | 0.041 | 0.035 | 0.023 | -0.0080 [-0.0110, -0.0054] |

## grip (mean over inference points; lower = closer to the ground-truth-view action)

| camera | suite | tasks | points | base | old | rwo | rwo_gt_have | rwo_gt_crack | rwo_gt_plane | rwo_gt_occ | old_gt_hole | rwo − old, task-level 95% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| yaw+60 | libero_object | 10 | 150 | 0.012 | 0.010 | 0.012 | 0.004 | 0.009 | 0.012 | 0.011 | 0.008 | +0.0017 [-0.0025, +0.0050] |
| yaw+60 | libero_spatial | 10 | 128 | 0.022 | 0.028 | 0.029 | 0.012 | 0.028 | 0.024 | 0.030 | 0.021 | +0.0015 [-0.0050, +0.0100] |
| yaw+60 | all | 20 | 278 | 0.017 | 0.018 | 0.020 | 0.008 | 0.018 | 0.018 | 0.020 | 0.014 | +0.0016 [-0.0023, +0.0060] |
| pitch+20 | libero_object | 5 | 75 | 0.020 | 0.008 | 0.007 | 0.007 | 0.007 | 0.008 | 0.007 | 0.007 | -0.0017 [-0.0050, +0.0000] |
| pitch+20 | libero_spatial | 5 | 62 | 0.030 | 0.014 | 0.012 | 0.010 | 0.004 | 0.008 | 0.004 | 0.006 | -0.0022 [-0.0108, +0.0065] |
| pitch+20 | all | 10 | 137 | 0.025 | 0.011 | 0.009 | 0.008 | 0.005 | 0.008 | 0.005 | 0.006 | -0.0019 [-0.0066, +0.0030] |

## pixel error against ground truth (mean absolute, 0–255)

| camera | base | old | rwo | rwo_gt_have | rwo_gt_crack | rwo_gt_plane | rwo_gt_occ | old_gt_hole |
|---|---|---|---|---|---|---|---|---|
| yaw+60 | 36.4 | 44.4 | 36.6 | 31.0 | 32.1 | 12.2 | 34.4 | 6.5 |
| pitch+20 | 29.7 | 41.0 | 37.7 | 27.7 | 34.9 | 13.5 | 37.0 | 11.0 |

## region shares (mean)

- yaw+60: old hit 0.44, crack 0.05, hole 0.50; rwo have 0.44, crack 0.24, plane 0.25, occ 0.07
- pitch+20: old hit 0.65, crack 0.04, hole 0.31; rwo have 0.65, crack 0.11, plane 0.22, occ 0.02
