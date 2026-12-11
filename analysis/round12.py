"""Round 12 analysis (plan: round12_plan.json, fixed before the episodes ran).

    python -I vla_analysis/round12.py <archive.tar.gz or results/eval dir> [more sources ...] [--out DIR]

F  fill of the forward warp: holes inpainted (xinp) or filled with the backward warp's colour (xbf), against the plain
   forward warp (planar fill) and the backward warp, with exact depth, 1% per-pixel noise and the sensor-like error k=2
C  area-matched control for round 11's oracle fill (xoga)
K  true view with 50% of the pixels replaced by the planar fill
S  sensor-like error at its fitted strength (sn1)
Each policy is judged separately. Intervals and p-values are task-level (round8.stat); Holm within each family.
Where a comparison might be read as "no difference", the task-level 90% interval is given for the 5-point margin.
Output: round12_report.md, round12_summary.json (use --out for trial runs on synthetic records).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from round3 import load  # noqa: E402
from round8 import stat, holm  # noqa: E402
from round10 import pairs, rate, cell, fmt  # noqa: E402

CAMS = ("yaw+45", "pitch+20")
MARGIN = 5.0


def tost(p, seed):
    """Task-level 90% interval of the paired difference (two one-sided tests at 5%) and whether it lies inside the margin."""
    import numpy as np
    if not p:
        return None
    tasks = sorted({k for k, _, _ in p})
    d = {t: [] for t in tasks}
    for k, a, b in p:
        d[k].append(a - b)
    n = sum(len(v) for v in d.values())
    sums = np.array([sum(d[t]) for t in tasks], float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(tasks), size=(10000, len(tasks)))
    cnt = np.array([len(d[t]) for t in tasks], float)
    boot = 100 * sums[idx].sum(1) / cnt[idx].sum(1)
    lo, hi = np.quantile(boot, [0.05, 0.95])
    return dict(lo90=float(lo), hi90=float(hi), equivalent=bool(lo > -MARGIN and hi < MARGIN), n=n)


def table(md, rows, title, C, seed, eq=()):
    S = [stat(p, seed + i) for i, (_, p) in enumerate(C)]
    hp = iter(holm([s["p_task"] for s in S if s]))
    md += ["", f"**{title}**", "", "| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm | 90% interval, within ±5? |",
           "|---|---|---|---|---|---|---|---|"]
    out = {}
    for i, ((name, p), s) in enumerate(zip(C, S)):
        if not s:
            md.append(f"| {name} | 0 | - | - | - | - | - | - |")
            continue
        q = next(hp)
        e = tost(p, seed + 500 + i) if name.split()[0] in eq else None
        ec = f"[{e['lo90']:+.1f}, {e['hi90']:+.1f}] {'yes' if e['equivalent'] else 'no'}" if e else ""
        md.append(f"| {name} | {s['n']} | {s['ref']:.1f} | {s['new']:.1f} | {fmt(s)} | {s['p_task']:.3g} | {q:.3g} | {ec} |")
        out[name] = dict(s, holm=q, tost=e)
    return out


def one(rows, errors, md, B):
    T = lambda mode: B + "+" + mode if mode else B  # noqa: E731
    res = {}
    # ---- cells
    md += ["## Cells (success %, episodes)", "", "| camera | depth | none | forward (planar fill) | forward + inpaint | forward + backward fill | backward |",
           "|---|---|---|---|---|---|---|"]
    cells = {}
    for cam in CAMS:
        for lv in ("", "dn1", "sn1", "sn2"):
            m = "depth" + ("+" + lv if lv else "")
            c = dict(none=rate(rows, B, [cam]), forward=rate(rows, T(m), [cam]), inpaint=rate(rows, T(m + "+xinp"), [cam]),
                     backfill=rate(rows, T(m + "+xbf"), [cam]), backward=rate(rows, T(m + "+rwo"), [cam]))
            cells[f"{cam}|{lv or 'exact'}"] = c
            md.append(f"| {cam} | {lv or 'exact'} | " + " | ".join(cell(c[k]) for k in ("none", "forward", "inpaint", "backfill", "backward")) + " |")
    res["cells"] = cells
    P = lambda a, b, cams=("yaw+45",): pairs(rows, T(a), T(b), list(cams))  # noqa: E731
    # ---- F
    C = [("F1 forward+inpaint vs forward, 1% noise", P("depth+dn1+xinp", "depth+dn1")),
         ("F2 backward vs forward+inpaint, 1% noise", P("depth+dn1+rwo", "depth+dn1+xinp")),
         ("F3 backward vs forward+backward fill, 1% noise", P("depth+dn1+rwo", "depth+dn1+xbf")),
         ("F4 1% noise vs exact, forward+inpaint", P("depth+dn1+xinp", "depth+xinp")),
         ("F5 forward+inpaint vs forward, sensor k=2", P("depth+sn2+xinp", "depth+sn2")),
         ("F6 backward vs forward+inpaint, sensor k=2", P("depth+sn2+rwo", "depth+sn2+xinp")),
         ("F7 backward vs forward+backward fill, sensor k=2", P("depth+sn2+rwo", "depth+sn2+xbf"))]
    res["F|yaw+45"] = table(md, rows, "F. Fill of the forward warp, yaw +45° (primary; Holm over F1–F7)", C, 1200, eq=("F2", "F3", "F6", "F7"))
    D = [("forward+inpaint vs forward, exact depth", P("depth+xinp", "depth")),
         ("backward vs forward+inpaint, exact depth", P("depth+rwo", "depth+xinp")),
         ("backward vs forward+backward fill, exact depth", P("depth+rwo", "depth+xbf")),
         ("forward+inpaint vs none, 1% noise", P("depth+dn1+xinp", "")),
         ("forward+inpaint vs none, sensor k=2", P("depth+sn2+xinp", ""))]
    res["F_desc|yaw+45"] = table(md, rows, "Descriptive, yaw +45°", D, 1230)
    Dp = [(f"forward+inpaint vs forward, {n}", P(f"depth{m}+xinp", f"depth{m}", ("pitch+20",))) for n, m in (("exact", ""), ("1% noise", "+dn1"), ("sensor k=2", "+sn2"))]
    Dp += [(f"backward vs forward+inpaint, {n}", P(f"depth{m}+rwo", f"depth{m}+xinp", ("pitch+20",))) for n, m in (("exact", ""), ("1% noise", "+dn1"), ("sensor k=2", "+sn2"))]
    res["F_desc|pitch+20"] = table(md, rows, "Descriptive, pitch +20°", Dp, 1260)
    # ---- C
    C = [("C1 area-matched true colour vs forward, 1% noise", P("depth+dn1+xoga", "depth+dn1")),
         ("C2 oracle fill of the holes vs area-matched, 1% noise", P("depth+dn1+xog", "depth+dn1+xoga"))]
    res["C|yaw+45"] = table(md, rows, "C. Area-matched control, yaw +45° (Holm over C1–C2)", C, 1300)
    # ---- K
    for ci, cam in enumerate(CAMS):
        C = [("K1 scattered 50% vs true view", P("depth+xms50", "depth+xgt", (cam,))), ("K1 band 50% vs true view", P("depth+xmc50", "depth+xgt", (cam,))),
             ("K2 scattered 50% vs scattered 40%", P("depth+xms50", "depth+xms40", (cam,))), ("band 50% vs band 40%", P("depth+xmc50", "depth+xmc40", (cam,))),
             ("scattered vs band, 50%", P("depth+xms50", "depth+xmc50", (cam,)))]
        res[f"K|{cam}"] = table(md, rows, f"K. True view with 50% replaced by the planar fill, {cam}", C, 1400 + 50 * ci)
    # ---- S
    C = [("S1 backward vs forward, sensor k=1 (both cameras)", P("depth+sn1+rwo", "depth+sn1", CAMS)),
         ("S2 backward vs none, sensor k=1 (both cameras)", P("depth+sn1+rwo", "", CAMS))]
    C += [(f"S3 forward k=1 vs forward exact, {cam}", P("depth+sn1", "depth", (cam,))) for cam in CAMS]
    C += [(f"backward k=1 vs backward exact, {cam}", P("depth+sn1+rwo", "depth+rwo", (cam,))) for cam in CAMS]
    res["S"] = table(md, rows, "S. Sensor-like error at its fitted strength", C, 1500, eq=("S1",))
    new = ("xinp", "xbf", "xoga", "xms50", "xmc50", "sn1")
    xerr = {k: v for k, v in errors.items() if v and k.startswith(B) and any(t in new for t in k.split("+")[1:])}
    md += ["", "## Episodes lost to errors (round-12 modes)", "", json.dumps(xerr, ensure_ascii=False) if xerr else "None."]
    res["errors_round12_modes"] = xerr
    return res


def main(sources, out_dir):
    rows, errors = load(sources)
    md = ["# Round 12: fill of the forward warp, and three controls (initial states 0–4)", "",
          f"Sources: {', '.join(Path(s).name for s in sources)}", "",
          "Plan fixed before the episodes ran (round12_plan.json, round12_SEAL.sha256). Two cameras, initial states used before: exploratory in scope.", ""]
    res = {}
    for B in ("pi05_libero", "openvla_oft"):
        if not any(k[0].startswith(B + "+") and any(t in k[0].split("+") for t in ("xinp", "xbf", "xoga", "sn1", "xms50")) for k in rows):
            continue
        md += [f"# {B}", ""]
        res[B] = one(rows, errors, md, B)
        md.append("")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "round12_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out_dir / "round12_summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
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
