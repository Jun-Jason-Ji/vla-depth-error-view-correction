"""Addendum to round10.py: backward vs forward (and each vs none) on the LIBERO-Plus variants, split by difficulty level
and by kind of change. Written after seeing the round 10 tables; descriptive, task-level intervals, no correction.
Usage: python -I vla_analysis/round10_levels.py <archive>"""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import round10 as R

rows, _ = R.load(sys.argv[1:])
B = "pi05_libero"
arms = {"none": B, "forward": B + "+depth", "backward": B + "+depth+rwo"}
got = {n: {} for n in arms}
for s, t, v, d in R.VARIANTS:
    for n, tg in arms.items():
        r = rows.get((tg, s, "lpv_" + v, t, 0))
        if r is not None:
            got[n][(s, t, v)] = (int(bool(r["success"])), d)
out = ["# Round 10 addendum: LIBERO-Plus variants by level and kind (descriptive, written after seeing the tables)", "",
       "| group | comparison | pairs | second | first | difference (task-level 95%) | p |", "|---|---|---|---|---|---|---|"]
groups = [(f"level {L}", lambda k, d, L=L: d == L) for L in range(1, 6)] + \
         [("levels 1-4", lambda k, d: d <= 4)] + [(kd, lambda k, d, kd=kd: R.kind(k[2]) == kd) for kd in ("direction", "distance", "orbit")]
for i, (name, f) in enumerate(groups):
    for j, (a, b) in enumerate((("backward", "forward"), ("backward", "none"), ("forward", "none"))):
        P = [((k[0], k[1]), got[a][k][0], got[b][k][0]) for k in got[a] if k in got[b] and f(k, got[a][k][1])]
        s = R.stat(P, 500 + 10 * i + j)
        out.append(f"| {name} " + R.row(f"{a} vs {b}", s))
txt = "\n".join(out) + "\n"
(HERE / "round10_levels.md").write_text(txt, encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8"); print(txt)
