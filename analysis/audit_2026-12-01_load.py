"""2026-12-01 审计用的独立复算：先跑 audit_load（读 jsonl 目录，写 flat.json），再跑 audit_stats（按任务聚类的区间、Holm 校正等）。
用法：python -I audit_2026-12-01_load.py <解压后的结果目录>；python -I audit_2026-12-01_stats.py"""
import json, sys, collections, math, random
from pathlib import Path
src = Path(sys.argv[1])
rows, err = {}, 0
for f in src.rglob("*.jsonl"):
    for line in open(f, encoding="utf-8"):
        try: r = json.loads(line)
        except ValueError: continue
        if r.get("error") is not None: err += 1; continue
        rows[(r.get("tag",""), r["suite"], r["camera"], r["task_id"], r["episode"])] = r
print("valid", len(rows), "err", err)
inv = collections.Counter((k[0], k[2]) for k in rows)
tags = collections.Counter(k[0] for k in rows)
for t, n in sorted(tags.items()): print(f"{n:6d} {t}  cams={sorted({c for (tt,c) in inv if tt==t})}")
eps = collections.Counter(k[4] for k in rows if k[0]=="pi05_libero"); print("base episodes idx", sorted(eps.items()))
json.dump({"|".join(map(str,k)): [bool(v["success"]), v.get("steps")] for k, v in rows.items()}, open("flat.json","w"))
