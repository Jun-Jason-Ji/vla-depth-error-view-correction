# Why OpenVLA-OFT does worse with rwo than with the old warp at yaw +60° (diagnosis, 2026-12-03)

Round 7 (V100, bf16): OFT at yaw +60°, initial states 0–4, 40 tasks: base 46.0%, old 55.5%, rwo 43.5%.
rwo − old = −12.0 points, task-level 95% interval [−20.0, −4.5], sign-flip p = 0.004 (one of five cameras; Holm ×5 ≈ 0.02).
π0.5 at the same camera: rwo − old = +15.0 [+4.5, +26.0].

## 1. The images are the same for both policies
The per-episode warp statistics (transferred / filled / plane / occluded shares) agree to three decimals between OFT
and π0.5. Whatever differs is in how OFT responds, not in what the warp produced.

## 2. The loss happens after the grasp (episode records, `scratchpad a4.py`)
| yaw +60° | lifted | median first lift step | success given lifted | success |
|---|---|---|---|---|
| OFT old | 82.5% | 65 | 61.2% | 55.5% |
| OFT rwo | 80.0% | 65 | 47.5% | 43.5% |
| π0.5 old | 92.0% | 63 | 71.2% | 73.0% |
| π0.5 rwo | 91.5% | 62 | 88.5% | 88.0% |

OFT grasps equally often and equally early with both warps; the whole deficit is in carrying and placing. Extra rwo
failures are "picked up but not placed" (61 vs 50) and drops (23 vs 14). Suites: libero_object 50 → 38, libero_spatial 66 → 50.

## 3. A single rwo frame does not mislead OFT more than an old-warp frame (open-loop counterfactual)
Script `vla_analysis/oft_yaw60_diag_20261203.py`, OFT 4-bit on the local RTX 5060 (V100 used bf16). OFT is rolled out
with the ground-truth training-view image; at every inference point it is also queried with other images (same wrist
image, state, prompt). Metric: mean |action − ground-truth-view action| over the 8-step chunk (6 arm dims). `summary.md`.

| camera | points | uncorrected | old | rwo | rwo − old (task-level 95%) |
|---|---|---|---|---|---|
| yaw +60° (20 tasks, steps 0–120) | 278 | 0.061 | 0.054 | 0.053 | −0.000 [−0.003, +0.002] |
| — of which after step 64 | 118 | (xyz) 0.111 | 0.105 | 0.106 | +0.001 [−0.005, +0.006] |
| yaw +60° late phase (steps ≥ 112, `../oft_yaw60_diag_late`) | 38 | 0.042 | 0.040 | 0.047 | +0.007 [−0.003, +0.017] |
| pitch +20° control (10 tasks) | 137 | 0.045 | 0.028 | 0.024 | −0.004 [−0.006, −0.003] |

* At pitch +20°, rwo is closer to the true-view action than old, matching its closed-loop gain (+8.5).
* At yaw +60°, both warps leave OFT almost as far from the true-view action as no correction, and rwo and old are
  indistinguishable on the states a successful rollout visits. With the true view OFT solves all 20 tasks within
  78–209 steps, so few late-phase points exist; there rwo is slightly worse (+0.007), not significant.
* Region hybrids: putting ground truth into rwo's plane-filled area (25% of the image, outside the displaced view)
  barely changes OFT's action (0.047 vs 0.053) although it cuts the pixel error from 36.6 to 12.2; the in-view
  content dominates. (The "transferred pixels" hybrid is confounded: at this baseline the transferred pixels form a
  sparse lattice over the whole visible area.)

## 4. What it looks like
`yaw+60_libero_object_t2_s96.png` (true | old | rwo | rwo regions | uncorrected): while carrying, the old warp draws
the gripper and object as a sparse, speckled but correctly placed shape; rwo draws them as a dilated grey blob with
inpainted patches around the gripper and basket rim (grey transferred, blue dilation fill, red plane fill, yellow
occlusion inpaint).

## Conclusion so far
The gap is real and lies entirely in the carry-and-place phase, but it is not a per-frame effect on the states of a
successful rollout: there OFT reacts to rwo and old images alike, and to both barely better than to the uncorrected
view. The remaining explanation is closed-loop: on the off-nominal states OFT reaches when it is driven by the
warped image (hovering, misaligned over the target, object in hand near the basket), the rwo rendering of the
gripper/object, smeared by dilation and inpainting, is worse for OFT than the old warp's speckled one. π0.5 tolerates
the smear and benefits from rwo's cleaner scene. This is a hypothesis, not yet shown.

## Not done (would settle it)
Closed-loop reproduction on the local GPU (4-bit): OFT driven by rwo and by old at yaw +60°, libero_object, 50
episodes each (~2 h), then the same open-loop counterfactual on states taken from the rwo-driven failures, plus a
hybrid that pastes the old warp's rendering of the robot (gripper mask) into the rwo image.

## Closed-loop reproduction on the local GPU (2026-12-03, `../oft_yaw60_closedloop`)
OFT 4-bit, libero_object, yaw +60°, initial states 0–4 (the same 50 episodes as V100 round 7), replan 8.

| | success | lifted | success given lifted | dropped |
|---|---|---|---|---|
| local 4-bit old | 26.0% | 74.0% | 35.1% | 20.0% |
| local 4-bit rwo | 20.0% | 62.0% | 32.3% | 14.0% |
| V100 bf16 old | 50.0% | 86.0% | 58.1% | 12.0% |
| V100 bf16 rwo | 38.0% | 86.0% | 44.2% | 24.0% |

Local rwo − old = −6.0 [−18.0, +6.0] (10 tasks, sign-flip p 0.57). The 4-bit model is far weaker than bf16 at this
camera (26% vs 50% with the old warp), and its failure pattern differs (it fails before lifting; rwo does not
drop more). The 4-bit model therefore cannot be used to locate the bf16 effect, and the follow-up counterfactuals
were not run. Settling it needs bf16 OFT (V100, after round 8), or the paper reports the gap as undiagnosed with the
post-grasp locus from section 2.
