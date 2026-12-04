# OFT yaw+60 counterfactual diagnosis (open loop, ground-truth-driven rollouts, 4-bit OFT)

## dev (mean over inference points; lower = closer to the ground-truth-view action)

| camera | suite | tasks | points | base | old | rwo | rwo_gt_have | rwo_gt_crack | rwo_gt_plane | rwo_gt_occ | old_gt_hole | rwo − old, task-level 95% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| yaw+60 | libero_object | 10 | 35 | 0.039 | 0.037 | 0.043 | 0.026 | 0.031 | 0.036 | 0.036 | 0.014 | +0.0028 [-0.0066, +0.0087] |
| yaw+60 | libero_spatial | 2 | 3 | 0.077 | 0.070 | 0.095 | 0.053 | 0.086 | 0.072 | 0.065 | 0.054 | +0.0300 [+0.0152, +0.0449] |
| yaw+60 | all | 12 | 38 | 0.042 | 0.040 | 0.047 | 0.028 | 0.036 | 0.039 | 0.038 | 0.017 | +0.0073 [-0.0025, +0.0165] |

## dev_xyz (mean over inference points; lower = closer to the ground-truth-view action)

| camera | suite | tasks | points | base | old | rwo | rwo_gt_have | rwo_gt_crack | rwo_gt_plane | rwo_gt_occ | old_gt_hole | rwo − old, task-level 95% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| yaw+60 | libero_object | 10 | 35 | 0.065 | 0.061 | 0.070 | 0.041 | 0.052 | 0.059 | 0.057 | 0.024 | +0.0046 [-0.0136, +0.0169] |
| yaw+60 | libero_spatial | 2 | 3 | 0.121 | 0.116 | 0.167 | 0.086 | 0.149 | 0.119 | 0.107 | 0.092 | +0.0584 [+0.0362, +0.0806] |
| yaw+60 | all | 12 | 38 | 0.070 | 0.066 | 0.078 | 0.045 | 0.059 | 0.064 | 0.061 | 0.029 | +0.0136 [-0.0044, +0.0315] |

## grip (mean over inference points; lower = closer to the ground-truth-view action)

| camera | suite | tasks | points | base | old | rwo | rwo_gt_have | rwo_gt_crack | rwo_gt_plane | rwo_gt_occ | old_gt_hole | rwo − old, task-level 95% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| yaw+60 | libero_object | 10 | 35 | 0.075 | 0.043 | 0.068 | 0.029 | 0.032 | 0.046 | 0.050 | 0.025 | +0.0260 [-0.0178, +0.0688] |
| yaw+60 | libero_spatial | 2 | 3 | 0.167 | 0.083 | 0.042 | 0.000 | 0.083 | 0.000 | 0.042 | 0.042 | -0.0625 [-0.1250, +0.0000] |
| yaw+60 | all | 12 | 38 | 0.082 | 0.046 | 0.066 | 0.026 | 0.036 | 0.043 | 0.049 | 0.026 | +0.0112 [-0.0312, +0.0529] |

## pixel error against ground truth (mean absolute, 0–255)

| camera | base | old | rwo | rwo_gt_have | rwo_gt_crack | rwo_gt_plane | rwo_gt_occ | old_gt_hole |
|---|---|---|---|---|---|---|---|---|
| yaw+60 | 34.3 | 47.0 | 35.2 | 29.8 | 30.6 | 14.7 | 30.5 | 6.2 |

## region shares (mean)

- yaw+60: old hit 0.41, crack 0.05, hole 0.54; rwo have 0.41, crack 0.26, plane 0.19, occ 0.14
