"""Build round 12 (2026-12-08; baselines and controls asked for by an independent review of the submission pack).

Both policies, initial states 0-4, 40 tasks, 200 episodes per cell, 18 cells = 3,600 episodes per policy:
  F  fill of the forward warp (9 cells): depth[+dn1|+sn2]+xinp at yaw+45 and pitch+20; depth[+dn1|+sn2]+xbf at yaw+45
  C  area-matched control for the oracle fill (1 cell): depth+dn1+xoga at yaw+45
  K  larger missing area on the true view (4 cells): depth+xms50, depth+xmc50 at both cameras
  S  sensor-like error at its fitted strength (4 cells): depth+sn1, depth+sn1+rwo at both cameras
Reference cells already recorded for both policies: base, depth, depth+dn1, depth+rwo, depth+dn1+rwo, depth+sn2,
depth+sn2+rwo, depth+dn1+xog, depth+xgt, depth+xms40, depth+xmc40.

Writes the plan (round12_plan.json), the evaluation plans, pool/run scripts next to libero_eval_n.py in both bundles,
one update archive for both machines (with the launcher r12_go.sh), and round12_SEAL.sha256 (plan, analysis script, evaluation code). Earlier evaluation files
are not modified.
    python -I vla_analysis/make_round12.py
"""
import hashlib
import json
import shutil
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PACK = ROOT / "UR5真机实验包"
A = PACK / "code/a100_openpi/ur5_vla_bundle_20261127/a100"
V = PACK / "code/v100_r7/ur5_vla_v100_r7/v100"
SUITES = ["libero_spatial", "libero_object", "libero_goal", "libero_10"]
BOTH = ("yaw+45", "pitch+20")
CELLS = ([("F", m, c) for m in ("depth+dn1+xinp", "depth+sn2+xinp", "depth+xinp") for c in BOTH]
         + [("F", m, "yaw+45") for m in ("depth+dn1+xbf", "depth+sn2+xbf", "depth+xbf")]
         + [("C", "depth+dn1+xoga", "yaw+45")]
         + [("K", m, c) for m in ("depth+xms50", "depth+xmc50") for c in BOTH]
         + [("S", m, c) for m in ("depth+sn1", "depth+sn1+rwo") for c in BOTH])
assert len(CELLS) == 18 and len(set(CELLS)) == 18

PLAN = {
    "round": 12,
    "written": "2026-12-08, before any round-12 episode ran",
    "status": "pre-specified (comparisons, tests and readings fixed here); exploratory in scope: two cameras, initial states 0-4 that earlier studies also used",
    "question": "Is the forward warp's sensitivity to scattered depth error a property of the direction of sampling or of the planar fill of its holes? "
                "Plus three controls that the mechanism section says were not run.",
    "design": {
        "policies": ["pi05_libero", "openvla_oft"], "cameras": list(BOTH), "initial_states": "0-4", "tasks": 40, "episodes_per_cell": 200,
        "cells": [{"family": f, "mode": m, "camera": c} for f, m, c in CELLS],
        "reference_cells_already_recorded": ["base", "depth", "depth+dn1", "depth+rwo", "depth+dn1+rwo", "depth+sn2", "depth+sn2+rwo",
                                             "depth+dn1+xog", "depth+xgt", "depth+xms40", "depth+xmc40"],
        "tokens": {
            "xinp": "forward warp; the pixels it leaves to the planar fill are inpainted (Telea, radius 3)",
            "xbf": "forward warp; those pixels take the backward warp's colour for the same depth and noise draw",
            "xoga": "forward warp; the true colour goes to as many randomly chosen transferred pixels as there are holes, holes keep the planar fill",
            "xms50 / xmc50": "round-11 part B at K = 50",
            "sn1": "sensor-like error model at its fitted strength (rounds 9 and 10 used 2 and 4)",
        },
    },
    "statistics": "paired episodes, task-level bootstrap interval and sign-flip permutation test (round8.stat, 10,000 resamples), two-sided, "
                  "Holm within each family and policy; each policy judged separately; primary camera yaw+45, pitch+20 descriptive. "
                  "Where a comparison is read as no difference: two one-sided tests with a 5-point margin (task-level 90% interval inside +-5).",
    "comparisons": {
        "F1": {"new": "depth+dn1+xinp", "ref": "depth+dn1", "camera": "yaw+45", "question": "does a standard hole fill remove the loss from 1% noise?"},
        "F2": {"new": "depth+dn1+rwo", "ref": "depth+dn1+xinp", "camera": "yaw+45", "question": "is the backward warp still better once the forward warp's holes are inpainted?"},
        "F3": {"new": "depth+dn1+rwo", "ref": "depth+dn1+xbf", "camera": "yaw+45", "question": "same fill, different transfer: does the direction of sampling matter by itself?"},
        "F4": {"new": "depth+dn1+xinp", "ref": "depth+xinp", "camera": "yaw+45", "question": "what 1% noise still costs the inpainted forward warp"},
        "F5": {"new": "depth+sn2+xinp", "ref": "depth+sn2", "camera": "yaw+45", "question": "F1 under the sensor-like error"},
        "F6": {"new": "depth+sn2+rwo", "ref": "depth+sn2+xinp", "camera": "yaw+45", "question": "F2 under the sensor-like error"},
        "F7": {"new": "depth+sn2+rwo", "ref": "depth+sn2+xbf", "camera": "yaw+45", "question": "F3 under the sensor-like error"},
        "C1": {"new": "depth+dn1+xoga", "ref": "depth+dn1", "camera": "yaw+45", "question": "does the true colour on an equal number of transferred pixels help?"},
        "C2": {"new": "depth+dn1+xog", "ref": "depth+dn1+xoga", "camera": "yaw+45", "question": "oracle colour in the holes against oracle colour on an equal area elsewhere"},
        "K1": {"new": ["depth+xms50", "depth+xmc50"], "ref": "depth+xgt", "cameras": list(BOTH), "question": "loss at 50% missing area"},
        "K2": {"new": "depth+xms50", "ref": "depth+xms40", "cameras": list(BOTH), "question": "does the loss keep growing from 40% to 50%?"},
        "S1": {"new": "depth+sn1+rwo", "ref": "depth+sn1", "cameras": "pooled over both, as in round 9", "question": "backward against forward at the fitted error strength"},
        "S2": {"new": "depth+sn1+rwo", "ref": "base", "cameras": "pooled over both", "question": "backward against no correction at the fitted strength"},
        "S3": {"new": "depth+sn1", "ref": "depth", "cameras": list(BOTH), "question": "what the fitted strength costs the forward warp"},
    },
    "readings_fixed_in_advance": [
        "F2/F6 show the backward warp ahead of the inpainted forward warp (interval excludes zero): the paper keeps its recommendation and reports by how much a standard fill narrows the gap (F1/F5).",
        "F2/F6 equivalent within 5 points: the paper states that the tolerance comes from how the holes are filled, not from backward sampling, and recommends either; title and abstract keep 'error shape', the remedy section is rewritten.",
        "F2/F6 neither (no difference detected, equivalence not shown): reported as such, without a recommendation between the two.",
        "F3/F7 interval excludes zero: the direction of sampling matters beyond the fill; otherwise the paper says the two warps differ through their fill only.",
        "C2 positive and C1 near zero: the loss is specific to the hole pixels, as the mechanism claims. C1 as large as the oracle fill's gain: the mechanism section is corrected to say that true colour on any equal area recovers the loss.",
        "K2: reported as measured; it replaces the sentence that K = 50 was not run.",
        "S1-S3: reported as measured; they replace the limitation that the fitted strength was not run.",
    ],
    "not_decided_by_this_round": "closed-loop validation on a real robot; forward splats with a larger footprint",
}

(HERE / "round12_plan.json").write_text(json.dumps(PLAN, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def plan_text(head):
    out = [head]
    for fam in "FCKS":
        out.append(f"# family {fam}")
        for f, m, c in CELLS:
            if f == fam:
                out += [f"{s} {c} 5 {m}" for s in SUITES]
    return out


def patch(d, src, dst, reps):
    t = (d / src).read_text(encoding="utf-8")
    for a, b, n in reps:
        assert t.count(a) == n, (src, a, t.count(a))
        t = t.replace(a, b)
    (d / dst).write_text(t, encoding="utf-8", newline="\n")


pa = plan_text("# round 12 (fill of the forward warp, and three controls). line: suite camera trials mode")
(A / "eval_plan12.txt").write_text("\n".join(pa) + "\n", encoding="utf-8", newline="\n")
po = plan_text("# round 12, OpenVLA-OFT part: same cells as eval_plan12.txt on the A100. Run with pool_n.py / libero_eval_n.py.")
(V / "eval_plan12o.txt").write_text("\n".join(po) + "\n", encoding="utf-8", newline="\n")
lines = [x for x in pa if not x.startswith("#")]
assert len(lines) == 18 * 4 == len(set(lines)) and lines == [x for x in po if not x.startswith("#")]

shutil.copyfile(A / "libero_eval_n.py", V / "libero_eval_n.py")
patch(A, "pool_m.py", "pool_n.py", [("libero_eval_m.py", "libero_eval_n.py", 2)])
patch(A, "run_pool_m.sh", "run_pool_n.sh", [('"$HERE/pool_m.py"', '"$HERE/pool_n.py"', 1), ("a100/libero_eval_m.py", "a100/libero_eval_n.py", 2)])
patch(V, "pool_m.py", "pool_n.py", [("libero_eval_m.py", "libero_eval_n.py", 2)])
patch(V, "v100_run_m.sh", "v100_run_n.sh", [('"$HERE/pool_m.py"', '"$HERE/pool_n.py"', 1), ("$HERE/libero_eval_m.py", "$HERE/libero_eval_n.py", 1),
                                            ("eval_plan11o.txt", "eval_plan12o.txt", 1)])


GO = PACK / "code" / "r12_go.sh"
FILES = [(A / n, f"ur5_vla_bundle_20261127/a100/{n}") for n in ("libero_eval_n.py", "pool_n.py", "run_pool_n.sh", "eval_plan12.txt")]     + [(V / n, f"ur5_vla_v100_r7/v100/{n}") for n in ("libero_eval_n.py", "pool_n.py", "v100_run_n.sh", "eval_plan12o.txt")]     + [(GO, "r12_go.sh")]
out = PACK / "ur5_vla_r12_20261208.tar"          # one archive for both machines; r12_go.sh finds out where it is
with tarfile.open(out, "w") as t:
    for src, arc in FILES:
        assert b"\r\n" not in src.read_bytes(), src
        info = t.gettarinfo(src, arcname=arc)
        info.mode = 0o755 if arc.endswith(".sh") else 0o644
        with open(src, "rb") as fh:
            t.addfile(info, fh)
sha = hashlib.sha256(out.read_bytes()).hexdigest()
Path(str(out) + ".sha256").write_text(f"{sha}  {out.name}\n")
print(out.name, out.stat().st_size, sha)
for old in ("ur5_vla_a100_20261208_r12.tar", "ur5_vla_v100_r12oft_20261208.tar"):
    for q in (PACK / old, PACK / (old + ".sha256")):
        q.unlink(missing_ok=True)

seal = []
for p in (HERE / "round12_plan.json", HERE / "round12.py", A / "libero_eval_n.py", A / "eval_plan12.txt", V / "eval_plan12o.txt",
          A / "libero_eval_m.py", A / "libero_eval_x.py", A / "libero_eval.py"):
    seal.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}")
(HERE / "round12_SEAL.sha256").write_text("\n".join(seal) + "\n", encoding="utf-8", newline="\n")
print("\n".join(seal))
print("plan lines", len(lines), "episodes per policy", len(lines) * 50)
