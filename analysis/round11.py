"""Round 11 analysis: controlled test of the mechanism (plan: round11_plan.json, fixed before the episodes ran).

    python -I vla_analysis/round11.py <archive.tar.gz or results/eval dir> [more sources ...] [--out DIR]

A  same missing mask, different fill: the pixels the forward warp leaves to the planar fill get the true colour
   (xog all, xogr robot pixels only, xogb the others), with exact depth and with 1% / 3% per-pixel noise.
B  the true training view with K% of the pixels replaced by the planar fill, scattered (xms) or as one band (xmc).
Intervals and p-values are task-level (round8.stat); Holm within each family and camera.
Output: round11_report.md, round11_summary.json (use --out for trial runs on synthetic records).
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from round3 import load  # noqa: E402
from round8 import stat, holm  # noqa: E402
from round10 import pairs, rate, cell, fmt  # noqa: E402

B = "pi05_libero"
CAMS = ("yaw+45", "pitch+20")
KS = (10, 25, 40)


def T(mode):
    return B + "+" + mode if mode else B


def wstat(rows, tag, cam, key):
    v = [r["warp"][key] for (t, s, c, task, ep), r in rows.items() if t == tag and c == cam and ep < 5 and key in (r.get("warp") or {})]
    return float(np.mean(v)) if v else None


def table(md, rows, title, C, seed):
    S = [stat(p, seed + i) for i, (_, p) in enumerate(C)]
    hp = iter(holm([s["p_task"] for s in S if s]))
    md += ["", f"**{title}**", "", "| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |", "|---|---|---|---|---|---|---|"]
    out = {}
    for (name, _), s in zip(C, S):
        if not s:
            md.append(f"| {name} | 0 | - | - | - | - | - |")
            continue
        q = next(hp)
        md.append(f"| {name} | {s['n']} | {s['ref']:.1f} | {s['new']:.1f} | {fmt(s)} | {s['p_task']:.3g} | {q:.3g} |")
        out[name] = dict(s, holm=q)
    return out


def one(rows, errors, md):
    res = {}
    # ---- A
    md += ["## A. Same missing mask, different fill (forward warp)", "",
           "“oracle fill”: every pixel the forward warp leaves to the planar fill gets the true training-view colour; "
           "“robot only” / “background only”: only those pixels that do / do not show the moving robot.", "",
           "| camera | depth | none | forward | oracle fill | robot only | background only | backward (recorded earlier) | unfilled share | of it robot |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    cells = {}
    for cam in CAMS:
        for lv in ("", "dn1", "dn3"):
            m = "depth" + ("+" + lv if lv else "")
            c = {"none": rate(rows, B, [cam]), "forward": rate(rows, T(m), [cam]), "oracle": rate(rows, T(m + "+xog"), [cam]),
                 "robot": rate(rows, T(m + "+xogr"), [cam]), "background": rate(rows, T(m + "+xogb"), [cam]), "backward": rate(rows, T(m + "+rwo"), [cam])}
            hole, hrob = wstat(rows, T(m + "+xog"), cam, "m_hole_frac"), wstat(rows, T(m + "+xog"), cam, "m_hole_robot_frac")
            cells[f"{cam}|{lv or 'exact'}"] = dict(c, hole_frac=hole, hole_robot_frac=hrob)
            md.append(f"| {cam} | {lv or 'exact'} | " + " | ".join(cell(c[k]) for k in ("none", "forward", "oracle", "robot", "background", "backward"))
                      + f" | {100 * hole:.1f}% | {100 * hrob:.1f}% |" if hole is not None else f"| {cam} | {lv or 'exact'} | " + " | ".join(cell(c[k]) for k in c) + " | - | - |")
    res["A_cells"] = cells
    for ci, cam in enumerate(CAMS):
        P = lambda a, b: pairs(rows, T(a), T(b), [cam])
        C = [("A1 oracle fill vs forward, 1% noise", P("depth+dn1+xog", "depth+dn1")),
             ("A2 1% noise vs exact, both with oracle fill", P("depth+dn1+xog", "depth+xog")),
             ("A3 oracle fill vs forward, exact depth", P("depth+xog", "depth")),
             ("A4r robot-only fill vs forward, 1% noise", P("depth+dn1+xogr", "depth+dn1")),
             ("A4b background-only fill vs forward, 1% noise", P("depth+dn1+xogb", "depth+dn1")),
             ("A5 oracle fill vs forward, 3% noise", P("depth+dn3+xog", "depth+dn3")),
             ("robot-only fill vs forward, exact depth", P("depth+xogr", "depth")),
             ("background-only fill vs forward, exact depth", P("depth+xogb", "depth")),
             ("oracle fill (1% noise) vs forward with exact depth", P("depth+dn1+xog", "depth")),
             ("oracle fill (exact) vs none", P("depth+xog", "")),
             ("oracle fill (1% noise) vs backward (1% noise)", P("depth+dn1+xog", "depth+dn1+rwo"))]
        res[f"A|{cam}"] = table(md, rows, f"Comparisons at {cam}" + (" (primary)" if cam == "yaw+45" else " (descriptive: 1% noise costs little here)"), C, 1100 + 50 * ci)
    # ---- B
    md += ["", "## B. Controlled missing area on the true training view", "",
           "K% of the pixels of the true training view are replaced by the planar fill: scattered (new draw every frame) or one vertical band "
           "(position fixed per episode). “wrong”: share of the image whose replaced pixel differs visibly from the true one.", "",
           "| camera | true view | " + " | ".join(f"scattered {k}%" for k in KS) + " | " + " | ".join(f"band {k}%" for k in KS) + " |", "|---|---|" + "---|" * 6]
    bc = {}
    for cam in CAMS:
        c = [cell(rate(rows, T("depth+xgt"), [cam]))]
        bc[f"{cam}|xgt"] = rate(rows, T("depth+xgt"), [cam])
        for p in ("s", "c"):
            for k in KS:
                r, w = rate(rows, T(f"depth+xm{p}{k}"), [cam]), wstat(rows, T(f"depth+xm{p}{k}"), cam, "m_mask_wrong_frac")
                bc[f"{cam}|xm{p}{k}"] = dict(rate=r, wrong_frac=w, robot_frac=wstat(rows, T(f"depth+xm{p}{k}"), cam, "m_mask_robot_frac"))
                c.append(cell(r) + (f", wrong {100 * w:.1f}%" if w is not None else ""))
        md.append(f"| {cam} | " + " | ".join(c) + " |")
    res["B_cells"] = bc
    for ci, cam in enumerate(CAMS):
        P = lambda a, b: pairs(rows, T(a), T(b), [cam])
        C = [(f"scattered {k}% vs true view", P(f"depth+xms{k}", "depth+xgt")) for k in KS]
        C += [(f"band {k}% vs true view", P(f"depth+xmc{k}", "depth+xgt")) for k in KS]
        C += [(f"B2 scattered vs band, {k}%", P(f"depth+xms{k}", f"depth+xmc{k}")) for k in KS]
        C += [("B2 scattered vs band, pooled over K", sum((P(f"depth+xms{k}", f"depth+xmc{k}") for k in KS), [])),
              ("true view at the displaced camera vs none", P("depth+xgt", ""))]
        res[f"B|{cam}"] = table(md, rows, f"Comparisons at {cam}", C, 1300 + 50 * ci)
    nom = rate(rows, B, ["nominal"])
    md += ["", f"Unmoved camera, no correction (recorded earlier): {cell(nom)}."]
    res["nominal"] = nom
    xerr = {k: v for k, v in errors.items() if v and k.startswith(B) and any(t in ("xog", "xogr", "xogb", "xgt") or t.startswith("xm") for t in k.split("+")[1:])}
    md += ["", "## Episodes lost to errors (round-11 modes)", "", json.dumps(xerr, ensure_ascii=False) if xerr else "None."]
    res["errors_round11_modes"] = xerr
    return res


def main(sources, out_dir):
    global B
    rows, errors = load(sources)
    md = ["# Round 11: controlled test of the mechanism (initial states 0–4)", "",
          f"Sources: {', '.join(Path(s).name for s in sources)}", "",
          "Plan fixed before the episodes ran (round11_plan.json). Two cameras: exploratory in scope. "
          "The OpenVLA-OFT run was added on 2026-12-06, before any round-11 episode of either policy had been analysed.", ""]
    res = {}
    for B in ("pi05_libero", "openvla_oft"):
        if not any(k[0].startswith(B + "+") and ("+xog" in k[0] or "+xgt" in k[0] or "+xm" in k[0]) for k in rows):
            continue
        md += [f"# {B}", ""]
        res[B] = one(rows, errors, md)
        md.append("")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "round11_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out_dir / "round11_summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    args = sys.argv[1:]
    out = HERE
    if "--out" in args:
        i = args.index("--out")
        out = Path(args[i + 1])
        del args[i:i + 2]
    assert args, __doc__
    main(args, out)
