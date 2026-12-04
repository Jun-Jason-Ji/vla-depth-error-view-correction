"""Summarise oft_yaw60_diag_20261203/points.jsonl: action deviation of each image version from the ground-truth-view
action, per camera and suite, with a task-level bootstrap for the rwo - old difference.
    python -I vla_analysis/oft_yaw60_diag_summary.py vla_analysis/oft_yaw60_diag_20261203"""
import json
import sys
from pathlib import Path

import numpy as np

D = Path(sys.argv[1])
R = [json.loads(l) for l in open(D / "points.jsonl", encoding="utf-8") if '"dev"' in l]
V = ["base", "old", "rwo", "rwo_gt_have", "rwo_gt_crack", "rwo_gt_plane", "rwo_gt_occ", "old_gt_hole"]
rng = np.random.default_rng(0)
out, md = {}, ["# OFT yaw+60 counterfactual diagnosis (open loop, ground-truth-driven rollouts, 4-bit OFT)", ""]
for metric in ("dev", "dev_xyz", "grip"):
    md += [f"## {metric} (mean over inference points; lower = closer to the ground-truth-view action)", "",
           "| camera | suite | tasks | points | " + " | ".join(V) + " | rwo − old, task-level 95% |",
           "|---|---|---|---|" + "---|" * (len(V) + 1)]
    for cam in ("yaw+60", "pitch+20"):
        for suite in ("libero_object", "libero_spatial", None):
            rs = [r for r in R if r["cam"] == cam and (suite is None or r["suite"] == suite)]
            if not rs:
                continue
            keys = sorted({(r["suite"], r["task"]) for r in rs})
            per = {k: {v: np.mean([r[metric][v] for r in rs if (r["suite"], r["task"]) == k]) for v in V} for k in keys}
            d = np.array([per[k]["rwo"] - per[k]["old"] for k in keys])
            bs = [rng.choice(d, len(d)).mean() for _ in range(5000)]
            mean = {v: float(np.mean([r[metric][v] for r in rs])) for v in V}
            out[f"{metric}|{cam}|{suite or 'all'}"] = dict(mean=mean, rwo_minus_old=float(d.mean()),
                                                         ci=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                                                         tasks=len(keys), points=len(rs))
            md.append(f"| {cam} | {suite or 'all'} | {len(keys)} | {len(rs)} | " + " | ".join(f"{mean[v]:.3f}" for v in V)
                      + f" | {d.mean():+.4f} [{np.percentile(bs, 2.5):+.4f}, {np.percentile(bs, 97.5):+.4f}] |")
    md.append("")
md += ["## pixel error against ground truth (mean absolute, 0–255)", "", "| camera | " + " | ".join(V) + " |",
       "|---|" + "---|" * len(V)]
for cam in ("yaw+60", "pitch+20"):
    rs = [r for r in R if r["cam"] == cam]
    if rs:
        md.append(f"| {cam} | " + " | ".join(f"{np.mean([r['mae'][v] for r in rs]):.1f}" for v in V) + " |")
md += ["", "## region shares (mean)", ""]
for cam in ("yaw+60", "pitch+20"):
    rs = [r for r in R if r["cam"] == cam]
    if rs:
        md.append(f"- {cam}: " + "; ".join(f"{w} " + ", ".join(f"{k} {np.mean([r['frac'][w][k] for r in rs]):.2f}"
                                                                  for k in rs[0]["frac"][w]) for w in rs[0]["frac"]))
(D / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
(D / "summary.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print("\n".join(md))
