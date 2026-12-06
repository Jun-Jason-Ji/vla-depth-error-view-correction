"""P4 addendum (2026-12-05, after review): scene-level view of the 20 pairs.

    python -I -X utf8 vla_analysis/p4_scene.py <p4 out dir>

The 20 pairs are 4 displaced views in each of 5 scenes, so pairs within a scene are not independent.
Per scene: mean paired difference backward - forward. Interval: bootstrap over the 5 scenes (all 5^5 resamples,
exact) and the range when one scene is left out. For the high-frequency ratio (1 = as in the real frame) the
script also counts in how many pairs each warp is closer to 1. Output: p4_scene.md, p4_scene.json in the same dir.
"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np

out = Path(sys.argv[1])
P = json.loads((out / "p4_results.json").read_text(encoding="utf-8"))["pairs"]
SC = sorted({p["scene"] for p in P})
KEYS = [("untransferred", 100, "unfilled (points)"), ("hf_ratio", 1, "high-frequency ratio"), ("mae", 1, "colour error")]
res, md = {}, ["# P4 addendum: the 20 pairs by scene", "",
               "Paired difference backward - forward, single depth frame. The pairs of one scene share the objects and the reference frame, "
               "so the scene is the independent unit; the interval resamples the 5 scenes (all 3,125 resamples).", "",
               "| measure | " + " | ".join(f"scene {s}" for s in SC) + " | mean | scene bootstrap 95% | leave-one-scene-out | pairs with backward lower |",
               "|---|" + "---|" * (len(SC) + 4)]
for k, mul, name in KEYS:
    per = {s: float(np.mean([(p["cells"]["single frame|backward"][k] - p["cells"]["single frame|forward"][k]) * mul for p in P if p["scene"] == s])) for s in SC}
    v = np.array([per[s] for s in SC])
    boots = np.sort([v[list(ix)].mean() for ix in itertools.product(range(len(v)), repeat=len(v))])
    lo, hi = float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))
    loo = [float(np.delete(v, i).mean()) for i in range(len(v))]
    low = sum((p["cells"]["single frame|backward"][k] < p["cells"]["single frame|forward"][k]) for p in P)
    res[k] = dict(per_scene=per, mean=float(v.mean()), lo=lo, hi=hi, loo=[min(loo), max(loo)], backward_lower=int(low),
                  scenes_backward_lower=int((v < 0).sum()))
    f = "{:+.1f}" if k != "hf_ratio" else "{:+.2f}"
    md.append(f"| {name} | " + " | ".join(f.format(per[s]) for s in SC) + f" | {f.format(v.mean())} | {f.format(lo)} to {f.format(hi)} | "
              f"{f.format(min(loo))} to {f.format(max(loo))} | {low}/20 |")
fw = np.array([p["cells"]["single frame|forward"]["hf_ratio"] for p in P])
bw = np.array([p["cells"]["single frame|backward"]["hf_ratio"] for p in P])
closer = int((np.abs(bw - 1) < np.abs(fw - 1)).sum())
res["hf_closeness"] = dict(backward_closer_to_1=closer, n=len(P), forward_above_1=int((fw > 1).sum()), backward_below_1=int((bw < 1).sum()),
                           forward_mean_abs_dev=float(np.abs(fw - 1).mean()), backward_mean_abs_dev=float(np.abs(bw - 1).mean()))
by_view = {}
for vname in sorted({p["view"] for p in P}):
    ii = [i for i, p in enumerate(P) if p["view"] == vname]
    by_view[vname] = int((np.abs(bw[ii] - 1) < np.abs(fw[ii] - 1)).sum())
res["hf_closeness"]["backward_closer_by_view"] = by_view
md += ["", "## High-frequency ratio: lower is not the same as closer to the real frame", "",
       f"Forward above 1 in {res['hf_closeness']['forward_above_1']}/20 pairs, backward below 1 in {res['hf_closeness']['backward_below_1']}/20. "
       f"Backward is closer to 1 in {closer}/20 pairs (by view: {by_view}); mean absolute deviation from 1: forward "
       f"{res['hf_closeness']['forward_mean_abs_dev']:.2f}, backward {res['hf_closeness']['backward_mean_abs_dev']:.2f}.",
       "So the forward output has too much high-frequency content (speckle) and the backward output too little (smoothing); "
       "neither is uniformly closer to the real frame on this measure."]
(out / "p4_scene.md").write_text("\n".join(md) + "\n", encoding="utf-8")
(out / "p4_scene.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print("\n".join(md))
