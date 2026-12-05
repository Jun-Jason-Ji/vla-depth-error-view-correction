"""Round 10 analysis (exploratory; runs requested by the audit of 2026-12-04, not sealed).

    python -I vla_analysis/round10.py <archive.tar.gz or results/eval dir> [more sources ...] [--out DIR]

P1  parameter sensitivity of the backward warp: growth iterations x occlusion margin at yaw +45, exact depth and 1% noise
P3  robot layer (moving links drawn as the training camera sees them) on three warps, two cameras, three error levels
P2  the 1,599 LIBERO-Plus camera variants, one episode each (initial state 0): none / forward / backward

Intervals and p-values are task-level (round8.stat: bootstrap over the 40 tasks, sign-flip permutation test).
Nothing here is confirmatory. Output: round10_report.md, round10_summary.json (use --out for trial runs on fake data).
"""
import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from round3 import load  # noqa: E402
from round8 import stat, holm  # noqa: E402

EPS = set(range(5))
FILLS, OCCS = (6, 12, 24), (15, 30, 60)
VARIANTS = json.loads((HERE / "libero_plus_camera_variants.json").read_text())
PUBLISHED_BASE = {"pi05_libero": (72.0, 76.5), "openvla_oft": (62.5, 62.5)}   # CoRe-VLA / Homeward, uncorrected, all camera variants


def pairs(rows, ta, tb, cams, eps=EPS):
    out = []
    for (t, s, c, task, ep), r in rows.items():
        if t != ta or c not in cams or ep not in eps:
            continue
        ref = rows.get((tb, s, c, task, ep))
        if ref is not None:
            out.append(((s, task), int(bool(r["success"])), int(bool(ref["success"]))))
    return out


def rate(rows, tag, cams, eps=EPS):
    v = [bool(r["success"]) for (t, s, c, task, ep), r in rows.items() if t == tag and c in cams and ep in eps]
    return (100 * sum(v) / len(v), len(v)) if v else (None, 0)


def cell(x):
    return f"{x[0]:.1f} ({x[1]})" if x[1] else "-"


def fmt(s):
    return f"{s['diff']:+.1f} [{s['lo']:+.1f}, {s['hi']:+.1f}]" if s else "-"


def row(name, s, extra=""):
    if not s:
        return f"| {name} | 0 | - | - | - | - |{extra}"
    return f"| {name} | {s['n']} | {s['ref']:.1f} | {s['new']:.1f} | {fmt(s)} | {s['p_task']:.3g} |{extra}"


def p1(rows, B, md):
    """Parameter sensitivity. Tag of a grid point: centre has no x tokens."""
    def tag(noise, f, o):
        x = ([] if f == 12 else [f"xf{f}"]) + ([] if o == 30 else [f"xo{o}"])
        return "+".join([B, "depth"] + ([noise] if noise else []) + ["rwo"] + x)
    res = {}
    md += ["## P1. Parameter sensitivity of the backward warp (yaw +45°, initial states 0–4)", "",
           "Success (%) with the number of episodes; the centre (12 iterations, 3.0%) is the setting used in the paper.", ""]
    for noise, label in ((None, "exact depth"), ("dn1", "1% per-pixel noise")):
        md += [f"**{label}**", "", "| growth iterations | margin 1.5% | margin 3.0% | margin 6.0% |", "|---|---|---|---|"]
        for f in FILLS:
            md.append(f"| {f} | " + " | ".join(cell(rate(rows, tag(noise, f, o), ["yaw+45"])) for o in OCCS) + " |")
        md += ["", "| setting vs centre | pairs | centre | setting | difference (task-level 95%) | p |", "|---|---|---|---|---|---|"]
        S, names = [], []
        for f in FILLS:
            for o in OCCS:
                if (f, o) == (12, 30):
                    continue
                s = stat(pairs(rows, tag(noise, f, o), tag(noise, 12, 30), ["yaw+45"]), 100 + f + o)
                S.append(s); names.append(f"{f} it., {o / 10:.1f}%")
                md.append(row(names[-1], s))
        ok = [s for s in S if s]
        base = stat(pairs(rows, tag(noise, 12, 30), B, ["yaw+45"]), 7)
        worst = min(ok, key=lambda s: s["diff"]) if ok else None
        hp = holm([s["p_task"] for s in ok]) if ok else []
        res[noise or "clean"] = dict(grid={f"{f}|{o}": rate(rows, tag(noise, f, o), ["yaw+45"]) for f in FILLS for o in OCCS},
                                     vs_centre={n: s for n, s in zip(names, S)}, centre_vs_none=base,
                                     min_holm=min(hp) if hp else None)
        if ok:
            md += ["", f"Largest drop from the centre: {worst['diff']:+.1f} points; largest gain: "
                       f"{max(s['diff'] for s in ok):+.1f}. Smallest Holm-corrected p over the {len(ok)} settings: {min(hp):.3g}. "
                       f"For scale, the centre against no correction is {fmt(base)}."]
        md.append("")
    return res


def p3(rows, B, md):
    CAMS, LV = ["yaw+45", "pitch+20"], [None, "sn2", "sn4"]
    ARMS = [("forward", "depth"), ("fwd+rej+ref", "depth+fzr"), ("backward", "depth+rwo")]

    def tag(mode, lv, rob):
        parts = mode.split("+")
        return "+".join([B, parts[0]] + ([lv] if lv else []) + parts[1:] + (["xrob"] if rob else []))
    md += ["## P3. Robot layer (initial states 0–4)", "",
           "“+robot”: the moving robot links are drawn into the corrected image as the training camera sees them, rendered by "
           "the simulator from the current joint state (an upper bound on a kinematic render).", "",
           "| camera | depth error | none | " + " | ".join(f"{n} | {n}+robot" for n, _ in ARMS) + " |", "|---|---|---|" + "---|---|" * len(ARMS)]
    cells = {}
    for cam in CAMS:
        for lv in LV:
            c = [cell(rate(rows, B, [cam]))]
            for n, m in ARMS:
                for rob in (False, True):
                    r = rate(rows, tag(m, lv, rob), [cam])
                    cells[f"{cam}|{lv or 'none'}|{n}{'+robot' if rob else ''}"] = r
                    c.append(cell(r))
            md.append(f"| {cam} | {lv or 'none'} | " + " | ".join(c) + " |")
    res = dict(cells=cells)
    for title, levels in (("with sensor-like errors (k = 2 and 4 pooled, both cameras)", ["sn2", "sn4"]), ("with exact depth (both cameras)", [None])):
        def P(a, ra, b, rb):
            out = []
            for lv in levels:
                tb = B if b is None else tag(b, lv, rb)
                out += pairs(rows, tag(a, lv, ra), tb, CAMS)
            return out
        C = [("forward+robot vs forward", P("depth", True, "depth", False)),
             ("fwd+rej+ref+robot vs fwd+rej+ref", P("depth+fzr", True, "depth+fzr", False)),
             ("backward+robot vs backward", P("depth+rwo", True, "depth+rwo", False)),
             ("backward+robot vs fwd+rej+ref+robot", P("depth+rwo", True, "depth+fzr", True)),
             ("backward (no robot) vs fwd+rej+ref+robot", P("depth+rwo", False, "depth+fzr", True)),
             ("backward+robot vs forward+robot", P("depth+rwo", True, "depth", True)),
             ("backward+robot vs none", P("depth+rwo", True, None, False)),
             ("fwd+rej+ref+robot vs none", P("depth+fzr", True, None, False))]
        S = [stat(p, 200 + i) for i, (_, p) in enumerate(C)]
        hp = iter(holm([s["p_task"] for s in S if s]))
        md += ["", f"**Comparisons {title}**", "", "| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |", "|---|---|---|---|---|---|---|"]
        for (name, _), s in zip(C, S):
            q = next(hp) if s else None
            md.append(row(name, s, f" {q:.3g} |" if s else " - |"))
            res[f"{'err' if levels[0] else 'clean'}|{name}"] = dict(s, holm=q) if s else None
    md.append("")
    return res


def kind(view):
    h, v, s, r, e = map(int, view.split("_"))
    k = [n for n, on in (("orbit", h or v), ("distance", s != 100), ("direction", r or e)) if on]
    return "+".join(k) or "none"


def p2(rows, B, md):
    arms = [("none", B), ("forward", B + "+depth"), ("backward", B + "+depth+rwo")]
    got = {n: {} for n, _ in arms}
    for s, t, v, d in VARIANTS:
        for n, tg in arms:
            r = rows.get((tg, s, "lpv_" + v, t, 0))
            if r is not None:
                got[n][(s, t, v)] = (int(bool(r["success"])), d, r.get("camera_info", {}).get("moved_m"))
    md += ["## P2. LIBERO-Plus camera variants (1,599 variants, one episode each, initial state 0)", "",
           "The variants are re-implemented from the published camera transform of LIBERO-Plus on the original LIBERO "
           "scenes; they are not run with the LIBERO-Plus code base.", ""]

    def tab(title, keyf, order=None):
        groups = collections.defaultdict(lambda: {n: [] for n, _ in arms})
        for n, _ in arms:
            for k, (ok, d, _) in got[n].items():
                groups[keyf(k, d)][n].append(ok)
                groups["all"][n].append(ok)
        keys = [k for k in (order or sorted(g for g in groups if g != "all")) if k in groups] + ["all"]
        out = [f"**{title}**", "", "| group | none | forward | backward |", "|---|---|---|---|"]
        res = {}
        for k in keys:
            c = [(100 * sum(groups[k][n]) / len(groups[k][n]), len(groups[k][n])) if groups[k][n] else (None, 0) for n, _ in arms]
            res[str(k)] = c
            out.append(f"| {k} | " + " | ".join(cell(x) for x in c) + " |")
        md.extend(out + [""])
        return res
    res = dict(by_suite=tab("By suite", lambda k, d: k[0], ["libero_spatial", "libero_object", "libero_goal", "libero_10"]),
               by_level=tab("By LIBERO-Plus difficulty level", lambda k, d: f"level {d}"),
               by_kind=tab("By kind of change", lambda k, d: kind(k[2])))

    def P(a, b):
        return [((k[0], k[1]), got[a][k][0], got[b][k][0]) for k in got[a] if k in got[b]]
    C = [("backward vs none", P("backward", "none")), ("forward vs none", P("forward", "none")), ("backward vs forward", P("backward", "forward"))]
    S = [stat(p, 300 + i) for i, (_, p) in enumerate(C)]
    hp = iter(holm([s["p_task"] for s in S if s]))
    md += ["| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |", "|---|---|---|---|---|---|---|"]
    for (name, _), s in zip(C, S):
        q = next(hp) if s else None
        md.append(row(name, s, f" {q:.3g} |" if s else " - |"))
        res[name] = dict(s, holm=q) if s else None
    n_base = len(got["none"])
    if n_base:
        b = 100 * sum(x[0] for x in got["none"].values()) / n_base
        lo, hi = PUBLISHED_BASE.get(B, (None, None))
        note = ""
        if lo is not None:
            okay = lo - 6 <= b <= hi + 6
            note = (f" Published uncorrected figures for this policy on these variants: {lo}–{hi}%. "
                    + ("Ours is within 6 points, so the re-implementation is consistent with the benchmark."
                       if okay else "**Ours differs by more than 6 points: the re-implemented cameras or the protocol do not match "
                                    "the benchmark, and these numbers must not be compared with published ones.**"))
            res["sanity"] = dict(ours=b, published=[lo, hi], consistent=okay)
        md += ["", f"Uncorrected success over {n_base} variants: {b:.1f}%.{note}"]
        mv = [x[2] for x in got["none"].values() if x[2] is not None]
        if mv:
            md.append(f"Camera displacement: median {sorted(mv)[len(mv) // 2] * 100:.0f} cm, maximum {max(mv) * 100:.0f} cm.")
    res["coverage"] = {n: len(got[n]) for n, _ in arms}
    md.append("")
    return res


def main(sources, out_dir):
    rows, errors = load(sources)
    md = ["# Round 10: parameter sensitivity, robot layer, LIBERO-Plus cameras (exploratory)", "",
          f"Sources: {', '.join(Path(s).name for s in sources)}", "",
          "Requested by the audit of 2026-12-04. Not sealed; all statements are exploratory. Task-level intervals and tests.", ""]
    xerr = {k: v for k, v in errors.items() if v and any(tok.startswith("x") for tok in k.split("+")[1:])}
    summary = dict(errors_round10_modes=xerr)
    for B in ("pi05_libero", "openvla_oft"):
        has = lambda sub: any(k[0].startswith(B + "+") and sub in k[0] for k in rows)
        if not (has("+xf") or has("+xo") or has("+xrob") or any(k[0].startswith(B) and k[2].startswith("lpv_") for k in rows)):
            continue
        md += [f"# {B}", ""]
        res = {}
        if has("+xf") or has("+xo"):
            res["P1"] = p1(rows, B, md)
        if has("+xrob"):
            res["P3"] = p3(rows, B, md)
        if any(k[0].startswith(B) and k[2].startswith("lpv_") for k in rows):
            res["P2"] = p2(rows, B, md)
        summary[B] = res
    md += ["## Episodes lost to errors (round-10 modes; LIBERO-Plus coverage is given by the episode counts above)", "",
           json.dumps(xerr, ensure_ascii=False) if xerr else "None."]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "round10_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out_dir / "round10_summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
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
