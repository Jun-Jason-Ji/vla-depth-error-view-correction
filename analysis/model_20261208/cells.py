"""Cell table for the dose-response model: one row per (policy, camera, mode) from the released records."""
import collections, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vla_analysis"))
import round3
OUT = Path(__file__).resolve().parent
rows = {}
for pol in ("a100_pi05", "v100_oft"):
    r, _ = round3.load([ROOT / "vla_release" / "records" / pol])
    rows.update(r)
one = next(v for v in rows.values() if "+depth" in v.get("tag", "") and v.get("warp"))
print("example keys", sorted(one.keys())); print("warp", json.dumps(one.get("warp"))[:600])
agg = collections.defaultdict(lambda: collections.defaultdict(list))
for (tag, suite, cam, task, ep), r in rows.items():
    pol, _, mode = tag.partition("+")
    c = agg[(pol, cam, mode)]
    c["succ"].append(bool(r["success"])); c["task"].append((suite, task)); c["ep"].append(ep)
    for k, v in (r.get("warp") or {}).items():
        if isinstance(v, (int, float)): c["w_" + k].append(v)
cells = []
for (pol, cam, mode), c in sorted(agg.items()):
    d = {"policy": pol, "camera": cam, "mode": mode, "n": len(c["succ"]), "success": sum(c["succ"]) / len(c["succ"]),
         "tasks": len(set(c["task"])), "eps": sorted(set(c["ep"]))}
    for k, v in c.items():
        if k.startswith("w_"): d[k[2:]] = sum(v) / len(v)
    cells.append(d)
json.dump(cells, open(OUT / "cells.json", "w"), indent=0)
print(len(rows), "episodes", len(cells), "cells")
import collections as C
print(C.Counter(d["mode"] for d in cells).most_common(60))
