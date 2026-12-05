"""Build the round-10 update for the A100 (2026-12-04; exploratory runs requested by the audit):
  P1  parameter sensitivity of the backward warp (growth iterations x occlusion margin), yaw +45, exact depth and 1% noise
  P3  robot layer on the forward, forward+rejection+reference and backward warps, yaw +45 and pitch +20, three error levels
  P2  all 1,599 LIBERO-Plus camera variants (one episode each, initial state 0): none / forward / backward
Writes eval_plan10.txt, pool_x.py and run_pool_x.sh next to libero_eval_x.py in the A100 bundle and packs
ur5_vla_a100_20261204_r10.tar (paths relative to /home/project). libero_eval.py is not modified.
    python -I vla_analysis/make_round10.py
"""
import hashlib
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "UR5真机实验包/code/a100_openpi/ur5_vla_bundle_20261127/a100"
SUITES = ["libero_spatial", "libero_object", "libero_goal", "libero_10"]

plan = ["# round 10 (exploratory). line: suite camera trials mode [tasks]", "# P1 parameter sensitivity (centre 12 / 3% was run in round 6)"]
for noise in ("", "dn1+"):
    for f in (6, 12, 24):
        for o in (15, 30, 60):
            if (f, o) == (12, 30):
                continue
            x = "+".join(([] if f == 12 else [f"xf{f}"]) + ([] if o == 30 else [f"xo{o}"]))
            plan += [f"{s} yaw+45 5 depth+{noise}rwo+{x}" for s in SUITES]
plan.append("# P3 robot layer")
for cam in ("yaw+45", "pitch+20"):
    for lv in ("", "sn2+", "sn4+"):
        for m in ("xrob", "fzr+xrob", "rwo+xrob"):
            plan += [f"{s} {cam} 5 depth+{lv}{m}" for s in SUITES]
plan.append("# P2 LIBERO-Plus camera variants (suite, task, view) from task_classification.json of sylvestf/LIBERO-plus")
variants = json.loads((ROOT / "vla_analysis/libero_plus_camera_variants.json").read_text())
assert len(variants) == 1599
for mode in ("base", "depth", "depth+rwo"):
    plan += [f"{s} lpv_{v} 1 {mode} {t}" for s, t, v, _ in variants]
(A / "eval_plan10.txt").write_text("\n".join(plan) + "\n", encoding="utf-8")
n_units = sum(1 if len(l.split()) == 5 else 10 for l in plan if not l.startswith("#"))
n_eps = sum((1 if len(l.split()) == 5 else 10) * int(l.split()[2]) for l in plan if not l.startswith("#"))


def patch(src, dst, reps):
    t = (A / src).read_text(encoding="utf-8")
    for a, b, n in reps:
        assert t.count(a) == n, (src, a, t.count(a))
        t = t.replace(a, b)
    (A / dst).write_text(t, encoding="utf-8", newline="\n")


patch("pool.py", "pool_x.py", [
    ('        for task in range(N_TASKS[suite]):\n            units.append(dict(suite=suite, camera=camera, trials=trials, mode=mode, task=task))',
     '        tasks = [int(x) for x in f[4].split(",")] if len(f) > 4 else range(N_TASKS[suite])\n'
     '        for task in tasks:\n            units.append(dict(suite=suite, camera=camera, trials=trials, mode=mode, task=task))', 1),
    ('os.path.join(HERE, "libero_eval.py")', 'os.path.join(HERE, "libero_eval_x.py")', 1),
    ('"a100/libero_eval.py"', '"a100/libero_eval_x.py"', 1),
    ('work = queue.Queue()', 'if os.environ.get("X_DRY"):\n    raise SystemExit(0)\nwork = queue.Queue()', 1),
])
patch("run_pool.sh", "run_pool_x.sh", [
    ('"$HERE/pool.py"', '"$HERE/pool_x.py"', 1),
    ('a100/libero_eval.py', 'a100/libero_eval_x.py', 2),
])

files = ["libero_eval_x.py", "pool_x.py", "run_pool_x.sh", "eval_plan10.txt"]
out = ROOT / "UR5真机实验包" / "ur5_vla_a100_20261204_r10.tar"
with tarfile.open(out, "w") as t:
    for n in files:
        t.add(A / n, arcname=f"ur5_vla_bundle_20261127/a100/{n}")
sha = hashlib.sha256(out.read_bytes()).hexdigest()
Path(str(out) + ".sha256").write_text(f"{sha}  {out.name}\n")
print(out, out.stat().st_size, sha)
print("plan lines", len([l for l in plan if not l.startswith('#')]), "units", n_units, "episodes", n_eps)
