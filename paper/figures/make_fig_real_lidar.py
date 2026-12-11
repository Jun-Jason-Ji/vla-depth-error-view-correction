"""Real-LiDAR example figure (paper Figure 3). Writes figures/fig_real_lidar.pdf and .png.

    python -I -X utf8 paper_vla_eaai/figures/make_fig_real_lidar.py [p4 output dir]

Two of the 20 displaced views (scene 1 view D, rotation 37 deg; scene 4 view C, rotation 30 deg) from the run of
vla_analysis/p4_capture.py at the measured board size (--scale 0.9964, default dir p4_capture/out_scale0996).
Columns: real frame at the reference view, displaced frame, forward warp, backward warp.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parents[1] / "p4_capture/out_scale0996"
ROWS = (("s1", "D"), ("s4", "C"))
COLS = (("real training view", "{s}_A_gt.png"), ("displaced view", "{s}_{v}_src.png"),
        ("forward warp", "{s}_{v}_forward.png"), ("backward warp", "{s}_{v}_backward.png"))
CELL, GAP, TOP = 300, 8, 34


def font(size):
    for name in ("arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


W = GAP + len(COLS) * (CELL + GAP)
H = TOP + len(ROWS) * (CELL + GAP)
im = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(im)
f = font(18)
for j, (title, pat) in enumerate(COLS):
    x = GAP + j * (CELL + GAP)
    d.text((x + CELL / 2, TOP / 2), title, font=f, fill="black", anchor="mm")
    for i, (s, v) in enumerate(ROWS):
        with Image.open(SRC / pat.format(s=s, v=v)) as cell:
            im.paste(cell.convert("RGB").resize((CELL, CELL), Image.Resampling.BICUBIC), (x, TOP + i * (CELL + GAP)))
im.save(HERE / "fig_real_lidar.png")
im.save(HERE / "fig_real_lidar.pdf", resolution=200.0)
print("ok", HERE / "fig_real_lidar.pdf", im.size, "from", SRC)
