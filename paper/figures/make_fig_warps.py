"""Schematic of the forward and the backward warp (paper Figure 2). Writes figures/fig_warps.pdf and .png.
    python -X utf8 paper_vla_eaai/figures/make_fig_warps.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = Path(__file__).resolve().parent
plt.rcParams.update({"font.family": "DejaVu Sans"})

FWD = ["displaced view:\ncolour + depth", "splat colour\npixels (nearest\nsurface wins)", "average\none-pixel\ncracks",
       "fill all other\npixels from the\ntable plane", "corrected\nimage"]
BWD = ["displaced view:\ndepth", "splat depth\n(nearest\nwins)", "grow depth into\ngaps, then 5$\\times$5\nmedian filter",
       "back-project;\nsample colour\nfrom displaced view", "occlusion test;\ninpaint hidden\npixels"]
NOTE_F = "Depth noise moves single colour pixels: specks, and holes that fall back to the table plane."
NOTE_B = "Small depth noise only shifts where each target pixel samples colour, by a fraction of a pixel."

fig, ax = plt.subplots(figsize=(7.0, 3.3))
ax.set_xlim(0, 100)
ax.set_ylim(0, 47)
ax.axis("off")
W, H, GAP = 17.2, 11.5, 3.3


def row(y, labels, colour, title, note):
    ax.text(0.3, y + H + 1.5, title, fontsize=9.5, fontweight="bold", color=colour, va="bottom")
    for i, lab in enumerate(labels):
        x = 0.3 + i * (W + GAP)
        last = i == len(labels) - 1
        ax.add_patch(FancyBboxPatch((x, y), W, H, boxstyle="round,pad=0.2,rounding_size=1.0",
                                    fc="#e6efe9" if last else "#f2f5f7", ec=colour, lw=1.1))
        ax.text(x + W / 2, y + H / 2, lab, ha="center", va="center", fontsize=7.4, linespacing=1.15)
        if i:
            ax.annotate("", xy=(x - 0.25, y + H / 2), xytext=(x - GAP + 0.25, y + H / 2),
                        arrowprops=dict(arrowstyle="-|>", color="#444", lw=0.9))
    ax.text(0.3, y - 1.4, note, fontsize=7.4, color=colour, style="italic", va="top")


row(30.0, FWD, "#b0442a", "Forward warp (splatting)", NOTE_F)
row(6.5, BWD, "#1f6f8b", "Backward warp (geometry first, colour second)", NOTE_B)
ax.text(0.3, 0.2, "In both, target pixels that nothing reaches (mostly outside the displaced camera's view) keep the table-plane fill.",
        fontsize=7.0, color="#555")
fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
fig.savefig(OUT / "fig_warps.pdf")
fig.savefig(OUT / "fig_warps.png", dpi=200)
print("ok", OUT / "fig_warps.pdf")
