# What depth errors break view correction for frozen vision-language-action policies, and why — code and data

Research code, pre-specified analysis plans and all per-episode records for the manuscript of the same title
(sim-only; LIBERO; frozen π0.5 and OpenVLA-OFT; third-person camera displaced and corrected by depth reprojection).

> **Archived on Zenodo:** [doi:10.5281/zenodo.24961824](https://doi.org/10.5281/zenodo.24961824) (concept DOI, always the latest version).
> All simulation rounds (3–13), the action-deviation test and the image-level check on real LiDAR recordings are analysed and included.
> Version 1.1.1 redraws the real-LiDAR figure from the run at the measured board size and adds a DOI to one reference. Version 1.1.0 adds rounds 12 and 13, the action-deviation test, the re-analysis for equivalence, and the revised manuscript; see "Changes in 1.1.0" below.
> Authors: Jun Ji, Pengwei Liu, Qiuhao Wang, Jiayi Liu, Kewen Bi, Shengjie Guo, Xiangyuan Ji,
> Xiaofei Ji (corresponding). Citation metadata: `CITATION.cff`, `.zenodo.json`.

## Layout

| path | content |
|---|---|
| `records/a100_pi05/`, `records/v100_oft/` | one JSON line per episode (π0.5 runs on an A100 up to round 11, OpenVLA-OFT on a V100). `records/SOURCES.txt` names the result archive each folder was extracted from, with its SHA-256. |
| `records/v100_pi05/` | π0.5 round 12, run on the V100 (software rendering, no native bfloat16; the manuscript states this and round 13 checks it). |
| `records/r13/work_pi05/`, `records/r13/work_oft/` | round 13, both policies, V100. |
| `records/actdev/work_oft/`, `records/actdev/work_pi05/` | action-deviation measurement: per episode, the distance between the policy's commands on the corrected image and on the true training view (`warp.a_dev`, `a_grip`, `a_p90`). |
| `records/snapshots.json` | for each analysis round, the byte length of every record file in the archive that round's report was computed from (files only grow by appended lines). |
| `code/a100/`, `code/v100/` | evaluation harness as run on the two servers: `libero_eval.py` (camera displacement, forward / backward warps, depth-error models, contact gate, episode records), policy servers, worker pool, evaluation plans `eval_plan*.txt`. |
| `analysis/round3.py` … `round11.py` | the analysis of each round; `roundN_report.md` / `roundN_summary.json` are the shipped outputs (reports are in Chinese, the working language of the project; the summaries are language-neutral). |
| `analysis/round8_plan.json`, `round9_plan.json`, `*_SEAL.sha256` | the two sealed studies: hypotheses, tests and decision rules, with the hashes of plan, analysis code and evaluation code recorded before any of their episodes ran. `round8_deviations.md` lists the deviations. |
| `analysis/round10_levels.py`, `make_round10.py`, `libero_plus_camera_variants.json` | round 10 (exploratory): parameter sweep, robot layer and 1,599 re-implemented LIBERO-Plus camera variants; the per-level addendum, the plan generator and the variant list. The round 10 harness is `code/a100/libero_eval_x.py`, a wrapper that leaves the sealed `libero_eval.py` untouched; the OpenVLA-OFT robot-layer run used the same wrapper on the V100 (`code/v100/libero_eval_x.py`, `pool_x.py`, `v100_run_x.sh`, `eval_plan10o.txt`). |
| `analysis/round11_plan.json`, `round11_SEAL.sha256`, `make_round11.py` | round 11 (exploratory, pre-specified): controlled test of the mechanism with both policies at yaw +45° and pitch +20°. (A) the pixels the forward warp leaves to the planar fill get the true training-view colour (all, arm only, the others); (B) the true training view with 10/25/40 % of its pixels replaced by the planar fill, scattered or as one band. Harness: `code/a100/libero_eval_m.py` and `code/v100/libero_eval_m.py` (wrappers; `pool_m.py`, `run_pool_m.sh` / `v100_run_m.sh`, `eval_plan11.txt` / `eval_plan11o.txt`). The 98 error lines in the π0.5 `depth+dn1+xog` records are 71 episodes interrupted when the policy server of a first attempt went down; all were rerun and are complete. |
| `analysis/round12.py`, `round12_plan.json`, `round12_SEAL.sha256`, `make_round12.py`, `round12_selftest.py` | round 12 (exploratory, pre-specified): hole filling of the forward warp (inpainting, backward-warp colour), area-matched control, 50 % replacement, sensor-like error at its fitted strength. Harness: `libero_eval_n.py`, `pool_n.py`, `eval_plan12.txt` (π0.5: `code/v100_pi05/`, also in `code/a100/`) and `eval_plan12o.txt` (`code/v100/`). `round12_report_OFTonly_20261209.md` is the report before the π0.5 records arrived. |
| `analysis/round13.py`, `round13_plan.json`, `round13_SEAL.sha256`, `make_round13.py`, `code/r13/` | round 13 (exploratory, pre-specified, yaw +45° only): six π0.5 reference cells rerun on the V100 as a hardware check; true colour restored by image zone (robot, objects of interest, rest) with Shapley shares; consensus over three depth captures for OpenVLA-OFT. `round13_report.md` also gives the round-12 π0.5 comparisons recomputed against same-machine references. |
| `analysis/actdev_20261209/`, `code/actdev/` | frozen out-of-sample test of action deviation as a predictor of success: `frozen_actdev.py` (models, baselines and reading rule fixed before any measurement; `actdev_SEAL.sha256`), its outputs `frozen_actdev_oft.json` / `frozen_actdev_pi05.json`, and the measurement harness. Training cells: `analysis/model_20261208/cells.json`. |
| `analysis/model_20261208/`, `analysis/wrongpix_20261209/` | two image-based predictors that failed out of sample (planar-fill share; share of wrong-coloured pixels): scripts, per-cell measurements (`out/*.jsonl`) and test outputs. |
| `analysis/review_reanalysis_20261207.py` (+ `.md`, `.json`) | post-hoc equivalence tests (±5 points) for the comparisons read as "no difference", and the multiplicity check of one perturbation cell. |
| `analysis/p4_capture.py`, `p4_scene.py`, `analysis/p4_capture_out/` | image-level check on real depth: 25 static phone-LiDAR clips (5 scenes × 5 views, Stray Scanner export) warped with the forward and backward code and compared with the real frame at the reference view. Shipped: the script, its report, summary and per-pair results, and the warped images. `p4_scene.py` adds the scene-level view of the 20 pairs (`p4_scene.md`). The recordings themselves (about 0.5 GB of video and depth) are not in this repository. |
| `analysis/warp_timing.py`, `warp_timing.json` | per-frame time of the two warps at 256 × 256 on one CPU. |
| `analysis/audit_2026-12-01_*.py`, `paper_tables.py` | task-level recomputation of the paper's tables. |
| `analysis/image_diag_20261130/` | image-level diagnosis of the forward warp (16 scenes per setting) and the script for the mechanism figure. |
| `analysis/fzr_diag_20261203/`, `oft_yaw60_*` | diagnoses of the reference-fill warp and of OpenVLA-OFT at yaw +60°. |
| `paper/` | LaTeX sources and PDF of the manuscript. |
| `verify.py`, `SHA256SUMS.txt` | checks every file, then recomputes rounds 6–13 and the action-deviation test from the records and compares with the shipped summaries. |

## Reproduce

```
pip install numpy scipy
python verify.py
```

Rounds 3–5 were computed from intermediate archives of the A100 run that were not retained; their records are all
contained in `records/a100_pi05/`, but the exact subsets are not, so `verify.py` lists them without re-deriving them.
The paper's task-level numbers for those studies come from `analysis/audit_2026-12-01_*.py` and `paper_tables.py`,
which use the full records.

Re-running the episodes needs the LIBERO simulator, the released π0.5 LIBERO checkpoint (openpi) and the
OpenVLA-OFT LIBERO checkpoint; `code/*/setup*.sh` and `oft_weights.sha256` document the environments and weights
used. Server-side default paths in the shell scripts refer to the machines the study ran on.

## Changes in 1.1.0

- Added rounds 12 and 13, the action-deviation test, the two failed image-based predictors and the equivalence re-analysis, with their records, plans, hashes and harness code; `verify.py` re-derives rounds 12, 13 and the action-deviation test.
- `records/v100_oft/` now comes from the later cumulative archive (it contains every earlier line unchanged; `snapshots.json` still gives the prefix each earlier report saw).
- Real-LiDAR check: the board squares were measured with a ruler (54.8 mm for a nominal 55 mm). `analysis/p4_capture_out/` is now the run at the measured size (`--scale 0.9964`); 1.0.x shipped a run at an estimated scale of 0.975. The differences are small (unfilled share 29.9 % against 14.1 %, before 29.5 % against 14.1 %). From 1.1.1 `paper/figures/fig_real_lidar.pdf` is drawn from this run (`make_fig_real_lidar.py`); in 1.1.0 it was still the figure of the earlier run.
- Manuscript revised: the loss is attributed to crudely filled pixels, about half of it on the robot's own pixels; the backward warp's pre-specified advantage is stated as an advantage over the planar fill; the remedy depends on the policy.

## Licence

Code: MIT (see `LICENSE`). Records, reports and figures: CC BY 4.0.
