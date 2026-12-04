"""汇总评测记录：每个任务集、每种相机位置的成功率。只用标准库。

    python3 aggregate.py <results/eval 目录> [输出的 json]
"""
import collections
import glob
import json
import os
import sys

folder = sys.argv[1]
rows = {}
for path in sorted(glob.glob(os.path.join(folder, "*.jsonl"))):
    for line in open(path, encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            key = (r.get("tag", ""), r["suite"], r["camera"], r["task_id"], r["episode"])
            if r.get("error") is None or key not in rows:      # 出错后重跑成功的，以成功那条为准
                rows[key] = r
cells = collections.defaultdict(lambda: dict(n=0, success=0, errors=0, seconds=0.0, infer_ms=0.0))
for (tag, suite, camera, _, _), r in rows.items():
    c = cells[(tag, camera, suite)]
    if r.get("error") is not None:
        c["errors"] += 1
        continue
    c["n"] += 1
    c["success"] += bool(r["success"])
    c["seconds"] += r.get("seconds", 0)
    c["infer_ms"] += r.get("infer_ms", 0)
summary = []
cameras = []
for (tag, camera, suite), c in cells.items():
    if (tag, camera) not in cameras:
        cameras.append((tag, camera))
    n = max(c["n"], 1)
    summary.append(dict(tag=tag, camera=camera, suite=suite, episodes=c["n"], success=c["success"],
                        rate=round(100 * c["success"] / n, 1), errors=c["errors"],
                        seconds_per_episode=round(c["seconds"] / n, 1), infer_ms=round(c["infer_ms"] / n, 1)))
suites = ["libero_spatial", "libero_object", "libero_goal", "libero_10", "libero_90"]
print(f"{'相机':<16}" + "".join(f"{s.replace('libero_', ''):>14}" for s in suites[:4]) + f"{'合计':>14}")
for tag, camera in cameras:
    line, total_n, total_s = f"{(tag + ' ' if tag else '') + camera:<16}", 0, 0
    for s in suites[:4]:
        c = cells.get((tag, camera, s))
        if c and c["n"]:
            line += f"{c['success']:>6}/{c['n']:<3}{100 * c['success'] / c['n']:>3.0f}%"
            total_n += c["n"]
            total_s += c["success"]
        else:
            line += f"{'-':>14}"
    line += f"{total_s:>6}/{total_n:<3}{100 * total_s / max(total_n, 1):>3.0f}%"
    print(line)
errors = sum(c["errors"] for c in cells.values())
if errors:
    print(f"出错没有计入的回合：{errors}")
if len(sys.argv) > 2:
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
