"""Paper figure for Section "Why scattered errors are so damaging" (2026-12-03).
(a) one libero_object scene at yaw +45 deg: training view, forward and backward warp with exact depth and with 3% per-pixel noise.
(b) the 30 measured cells of rounds 4-5 (forward warp): change in success against the change in the share of the image the
    forward warp fills from the plane, both relative to exact depth at the same camera. Images: 16 scenes per cell (out/diag.jsonl).
    python -I make_fig.py <out pdf>"""
import ast
import collections
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402

D = Path(__file__).parent
src = (D / "summ.py").read_text(encoding="utf-8")
MEASURED = ast.literal_eval(src[src.index("MEASURED = {") + len("MEASURED = "): src.index("}", src.index("MEASURED = {")) + 1])
cell = collections.defaultdict(list)
for line in open(D / "out" / "diag.jsonl", encoding="utf-8"):
    r = json.loads(line)
    cell[(r["cam"], r["var"], r["method"])].append(r)
f = lambda c, k: float(np.mean([r[k] for r in c if r.get(k) is not None]))
keys = [k for k in MEASURED if cell[(k[0], k[1], "old")]]
y = np.array([MEASURED[k] for k in keys], float)
x = {key: np.array([f(cell[(c, v, "old")], key) - f(cell[(c, "clean", "old")], key) for c, v in keys])
     for key in ("plane", "px_med", "mae_obj", "hf")}
rho = {k: spearmanr(v, y).statistic for k, v in x.items()}
print("n", len(keys), {k: round(v, 2) for k, v in rho.items()})

plt.rcParams.update({"font.size": 8, "font.family": "serif"})
fig = plt.figure(figsize=(7.0, 2.6))
names = [("G", "training\nview"), ("yaw+45_clean_old", "forward\nexact depth"), ("yaw+45_clean_rwo", "backward\nexact depth"),
         ("yaw+45_dn3_old", "forward\n3% noise"), ("yaw+45_dn3_rwo", "backward\n3% noise")]
for i, (n, t) in enumerate(names):
    ax = fig.add_axes([0.005 + i * 0.118, 0.30, 0.113, 0.6])
    ax.imshow(Image.open(D / "out" / "img" / f"libero_object_{n}.png"))
    ax.set_title(t, fontsize=7)
    ax.axis("off")
fig.text(0.30, 0.20, "(a) LIBERO-Object scene, yaw $+45^\\circ$", ha="center")
ax = fig.add_axes([0.665, 0.17, 0.32, 0.75])
colors = {"yaw+20": "#a6cee3", "yaw+30": "#1f78b4", "yaw+45": "#33a02c", "yaw+60": "#6a3d9a", "pitch+20": "#e6550d"}
for cam, col in colors.items():
    m = [i for i, k in enumerate(keys) if k[0] == cam]
    if m:
        ax.scatter(100 * x["plane"][m], y[m], s=14, color=col, label=cam.replace("+", " +"), zorder=3)
ax.axhline(0, color="0.6", lw=0.6)
ax.set_xlabel("change in plane-filled share (points)")
ax.set_ylabel("change in success (points)")
ax.legend(fontsize=6, frameon=False, loc="lower left")
ax.set_title(f"(b) forward warp, {len(keys)} cells: Spearman {rho['plane']:+.2f}", fontsize=7)
fig.savefig(sys.argv[1], bbox_inches="tight")
json.dump(dict(n=len(keys), spearman={k: float(v) for k, v in rho.items()}), open(D / "make_fig_stats.json", "w"), indent=1)
