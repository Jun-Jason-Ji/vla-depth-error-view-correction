"""Re-analysis requested by the mock review of 2026-12-07 (no new episodes; exploratory).

    python -I vla_analysis/review_reanalysis_20261207.py

E1  Equivalence (two one-sided tests, margin +-5 percentage points) for the comparisons the paper reads as
    "no difference detected": robot-layer study (both policies) and LIBERO-Plus camera variants (pi0.5).
    Equivalent at the 5% level if the task-level 90% bootstrap interval lies inside (-5, +5).
E2  The depth-scale +5% cell at yaw +45 (forward warp beat exact depth): Holm over all perturbation cells of
    Table 2, per-task concentration, and the direction of the effect over the scale cells.
Writes review_reanalysis_20261207.md / .json next to this script.
"""
import collections
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REL = HERE.parent / "vla_release" if (HERE.parent / "vla_release").is_dir() else HERE.parent   # project tree, or the release itself
sys.path.insert(0, str(REL / "analysis"))
from round3 import load  # noqa: E402
from round8 import holm, stat  # noqa: E402

BOOT, MARGIN, EPS = 10000, 5.0, set(range(5))
VARIANTS = json.loads((REL / "analysis" / "libero_plus_camera_variants.json").read_text())


def pairs(rows, ta, tb, cams, eps=EPS):
    out = []
    for (t, s, c, task, ep), r in rows.items():
        if t != ta or c not in cams or ep not in eps:
            continue
        ref = rows.get((tb, s, c, task, ep))
        if ref is not None:
            out.append(((s, task), int(bool(r["success"])), int(bool(ref["success"]))))
    return out


def ci90(P, seed):
    by = collections.defaultdict(list)
    for cl, a, b in P:
        by[cl].append(a - b)
    cls, rnd, bs = sorted(by), random.Random(seed), []
    for _ in range(BOOT):
        tot = cnt = 0
        for _ in cls:
            x = by[rnd.choice(cls)]
            tot += sum(x); cnt += len(x)
        bs.append(100 * tot / cnt)
    bs.sort()
    return bs[int(0.05 * BOOT)], bs[int(0.95 * BOOT) - 1]


def equiv(name, P, seed):
    s = stat(P, seed)
    lo, hi = ci90(P, seed + 1)
    return dict(name=name, n=s["n"], ref=s["ref"], new=s["new"], diff=s["diff"], lo95=s["lo"], hi95=s["hi"],
                lo90=lo, hi90=hi, equivalent=(lo > -MARGIN and hi < MARGIN))


def main():
    rows, _ = load([str(REL / "records" / "a100_pi05"), str(REL / "records" / "v100_oft")])
    md = ["# Re-analysis for the mock review of 2026-12-07 (exploratory, no new episodes)", ""]
    out = {}

    # ---------------- E1 equivalence
    E = []
    for B in ("pi05_libero", "openvla_oft"):
        def tg(mode, lv, rob):
            p = mode.split("+")
            return "+".join([B, p[0]] + ([lv] if lv else []) + p[1:] + (["xrob"] if rob else []))
        for name, a, ra, b, rb in (("backward+robot vs fwd+rej+ref+robot", "depth+rwo", True, "depth+fzr", True),
                                   ("backward (no robot) vs fwd+rej+ref+robot", "depth+rwo", False, "depth+fzr", True)):
            P = []
            for lv in ("sn2", "sn4"):
                P += pairs(rows, tg(a, lv, ra), tg(b, lv, rb), ["yaw+45", "pitch+20"])
            E.append(dict(policy=B, study="robot layer, sensor-like errors", **equiv(name, P, 500 + len(E))))
    B = "pi05_libero"
    got = {}
    for arm, tag in (("forward", B + "+depth"), ("backward", B + "+depth+rwo")):
        got[arm] = {(s, t, v): int(bool(rows[(tag, s, "lpv_" + v, t, 0)]["success"]))
                    for s, t, v, d in VARIANTS if (tag, s, "lpv_" + v, t, 0) in rows}
    P = [((k[0], k[1]), got["backward"][k], got["forward"][k]) for k in got["backward"] if k in got["forward"]]
    E.append(dict(policy=B, study="LIBERO-Plus variants, exact depth", **equiv("backward vs forward", P, 600)))
    md += ["## E1. Equivalence with a margin of +-5 points (TOST via the task-level 90% interval)", "",
           "| policy | study | comparison | n | second | first | diff | 95% | 90% | equivalent within 5? |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for e in E:
        md.append(f"| {e['policy']} | {e['study']} | {e['name']} | {e['n']} | {e['ref']:.1f} | {e['new']:.1f} | {e['diff']:+.1f} | "
                  f"[{e['lo95']:+.1f}, {e['hi95']:+.1f}] | [{e['lo90']:+.1f}, {e['hi90']:+.1f}] | {'yes' if e['equivalent'] else 'no'} |")
    out["E1"] = E

    # ---------------- E2 scale +5 %
    PERT = ["erot2", "erot5", "erot10", "etr2", "etr5", "dsc5", "dsc10", "dscm5", "ds2", "ds5", "dn1", "dn3", "dh10", "dh30",
            "dn1+med", "dn3+med", "dh30+fill"]
    cells = []
    for cam in ("yaw+45", "pitch+20"):
        for p in PERT:
            P = pairs(rows, f"{B}+depth+{p}", f"{B}+depth", [cam])
            s = stat(P, 700 + len(cells))
            cells.append(dict(cam=cam, pert=p, P=P, **s))
    hq = holm([c["p_task"] for c in cells])
    md += ["", "## E2. Depth scale +5% at yaw +45 (forward warp, pi0.5, states 0-4)", "",
           f"Holm over all {len(cells)} perturbation cells of Table 2:", "",
           "| camera | perturbation | n | exact | perturbed | diff [95%] | p | Holm |", "|---|---|---|---|---|---|---|---|"]
    for c, q in zip(cells, hq):
        c["holm"] = q
        md.append(f"| {c['cam']} | {c['pert']} | {c['n']} | {c['ref']:.1f} | {c['new']:.1f} | {c['diff']:+.1f} [{c['lo']:+.1f}, {c['hi']:+.1f}] | "
                  f"{c['p_task']:.3g} | {q:.3g} |")
    sc = next(c for c in cells if c["cam"] == "yaw+45" and c["pert"] == "dsc5")
    per = collections.Counter()
    for cl, a, b in sc["P"]:
        per[cl] += a - b
    top = per.most_common()
    pos = sum(v for _, v in top if v > 0)
    md += ["", f"Net episode gain of scale +5% over exact depth at yaw +45: {sum(per.values()):+d} episodes over {len(per)} tasks; "
               f"tasks with a net gain: {sum(1 for v in per.values() if v > 0)}, with a net loss: {sum(1 for v in per.values() if v < 0)}; "
               f"largest per-task gains: {[(f'{s}/{t}', v) for (s, t), v in top[:5]]}; "
               f"the five largest account for {sum(v for _, v in top[:5])} of {pos} gained episodes (gross)."]
    up = pairs(rows, f"{B}+depth+dsc5", f"{B}+depth", ["yaw+45", "pitch+20"]) + pairs(rows, f"{B}+depth+dsc10", f"{B}+depth", ["yaw+45", "pitch+20"])
    dn = pairs(rows, f"{B}+depth+dscm5", f"{B}+depth", ["yaw+45", "pitch+20"])
    su, sd = stat(up, 801), stat(dn, 802)
    md += [f"Pooled over both cameras: depth scaled up (+5%, +10%) {su['diff']:+.1f} [{su['lo']:+.1f}, {su['hi']:+.1f}] (n={su['n']}); "
           f"scaled down (-5%) {sd['diff']:+.1f} [{sd['lo']:+.1f}, {sd['hi']:+.1f}] (n={sd['n']})."]
    out["E2"] = dict(cells=[{k: v for k, v in c.items() if k != "P"} for c in cells], scale_up=su, scale_down=sd,
                     per_task_dsc5_yaw45={f"{s}/{t}": v for (s, t), v in per.items()})

    (HERE / "review_reanalysis_20261207.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (HERE / "review_reanalysis_20261207.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
