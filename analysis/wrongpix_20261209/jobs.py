"""Job list: every (camera, mode) depth cell of OpenVLA-OFT, old (cells.json) or new (round-12 archive)."""
import json, sys
from pathlib import Path
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H.parent))
import round3
cells = {(c["camera"], c["mode"]) for c in json.load(open(H.parent / "model_20261208" / "cells.json")) if c["policy"] == "openvla_oft"}
rows, _ = round3.load(sys.argv[1:])
cells |= {(k[2], k[0].partition("+")[2]) for k in rows if k[0].startswith("openvla_oft")}
jobs = sorted((cam, mode) for cam, mode in cells if mode.split("+")[0] == "depth")
other = sorted(c for c in cells if c not in jobs)
with open(H / "jobs.txt", "w", newline="\n") as f:
    for cam, mode in jobs:
        for s in ("libero_spatial", "libero_object", "libero_goal", "libero_10"):
            f.write(f"{s} {cam} {mode}\n")
print(len(jobs), "depth cells,", 4 * len(jobs), "jobs; not depth:", sorted({m for _, m in other}))
