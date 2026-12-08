"""Build the round-11 update for the A100 (2026-12-05; controlled test of the mechanism, requested by a mock review).

pi0.5, cameras yaw +45 and pitch +20, initial states 0-4, 40 tasks: 14 modes x 2 cameras x 200 episodes = 5,600.
  A  same missing mask, different fill:  depth[+dn1|+dn3]+xog, depth[+dn1]+xogr, depth[+dn1]+xogb
  B  controlled area and fragmentation on the true training view:  depth+xgt, depth+xms{10,25,40}, depth+xmc{10,25,40}
Reference cells already recorded: base, depth, depth+dn1, depth+dn3 (same cameras, same states).
Writes eval_plan11.txt, pool_m.py and run_pool_m.sh next to libero_eval_m.py in the A100 bundle and packs
ur5_vla_a100_20261205_r11.tar (paths relative to /home/project). libero_eval.py and libero_eval_x.py are not modified.
    python -I vla_analysis/make_round11.py
"""
import hashlib
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "UR5真机实验包/code/a100_openpi/ur5_vla_bundle_20261127/a100"
SUITES = ["libero_spatial", "libero_object", "libero_goal", "libero_10"]
MODES_A = ["depth+dn1+xog", "depth+xog", "depth+dn3+xog", "depth+dn1+xogr", "depth+dn1+xogb", "depth+xogr", "depth+xogb"]
MODES_B = ["depth+xgt"] + [f"depth+xm{p}{k}" for k in (25, 10, 40) for p in ("s", "c")]

plan = ["# round 11 (controlled test of the mechanism). line: suite camera trials mode"]
for title, modes in (("A same mask, different fill", MODES_A), ("B controlled area and fragmentation", MODES_B)):
    plan.append(f"# {title}")
    for m in modes:
        for cam in ("yaw+45", "pitch+20"):
            plan += [f"{s} {cam} 5 {m}" for s in SUITES]
(A / "eval_plan11.txt").write_text("\n".join(plan) + "\n", encoding="utf-8", newline="\n")
lines = [l for l in plan if not l.startswith("#")]
assert len(lines) == 14 * 2 * 4 and len(set(lines)) == len(lines)


def patch(src, dst, reps):
    t = (A / src).read_text(encoding="utf-8")
    for a, b, n in reps:
        assert t.count(a) == n, (src, a, t.count(a))
        t = t.replace(a, b)
    (A / dst).write_text(t, encoding="utf-8", newline="\n")


patch("pool_x.py", "pool_m.py", [("libero_eval_x.py", "libero_eval_m.py", 2)])
patch("run_pool_x.sh", "run_pool_m.sh", [('"$HERE/pool_x.py"', '"$HERE/pool_m.py"', 1), ("a100/libero_eval_x.py", "a100/libero_eval_m.py", 2)])

files = ["libero_eval_m.py", "pool_m.py", "run_pool_m.sh", "eval_plan11.txt"]
for n in files:
    assert b"\r\n" not in (A / n).read_bytes(), n
out = ROOT / "UR5真机实验包" / "ur5_vla_a100_20261205_r11.tar"
with tarfile.open(out, "w") as t:
    for n in files:
        t.add(A / n, arcname=f"ur5_vla_bundle_20261127/a100/{n}")
sha = hashlib.sha256(out.read_bytes()).hexdigest()
Path(str(out) + ".sha256").write_text(f"{sha}  {out.name}\n")
print(out, out.stat().st_size, sha)
print("plan lines", len(lines), "units", len(lines) * 10, "episodes", len(lines) * 50)
for n in files + ["libero_eval_x.py", "libero_eval.py"]:
    print(hashlib.sha256((A / n).read_bytes()).hexdigest(), n)
