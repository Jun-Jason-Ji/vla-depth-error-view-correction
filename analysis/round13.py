"""Round 13 analysis (plan: round13_plan.json, fixed before the episodes ran).

    python -I vla_analysis/round13.py <round-13 archive or dir> --ref <older source> [more ...] [--out DIR]

The round-13 source and the older sources are loaded separately, because family H compares the same cells
measured on two machines.
H  pi0.5 reference cells: V100 (this round) against A100 (older sources), +-5 point margin
Z  zone attribution: true colour in the robot (r), objects-of-interest (o) and rest (b) zones; Shapley shares
K  OpenVLA-OFT, consensus over 3 depth captures: action median (xk3a), depth fusion (xk3d), single capture
For pi0.5 the cells of this round replace the older ones wherever both exist (plan, family H, note).
Intervals and p-values are task-level; Holm within each family; each policy judged separately.
Output: round13_report.md, round13_summary.json (use --out for trial runs on synthetic records).
"""
import collections
import itertools
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from round3 import load  # noqa: E402
from round8 import stat, holm  # noqa: E402
from round10 import pairs, rate, cell, fmt  # noqa: E402
import round12  # noqa: E402

PLAN = json.loads((HERE / "round13_plan.json").read_text(encoding="utf-8"))
CAM = PLAN["camera"]
EPS = set(range(5))
MARGIN = 5.0
NB = 10000
ZONES = "rob"
SUBSETS = ["", "r", "o", "b", "ro", "rb", "ob", "rob"]
THIRD = 1.0 / 3.0


def pairs2(A, B, tag):
    """Same cell in two sources, paired by (suite, task, state)."""
    out = []
    for (t, s, c, task, ep), r in A.items():
        if t != tag or c != CAM or ep not in EPS:
            continue
        b = B.get((t, s, c, task, ep))
        if b is not None:
            out.append(((s, task), int(bool(r["success"])), int(bool(b["success"]))))
    return out


def contrast(vals, seed):
    """vals: list of (task, per-episode contrast value). Task-level bootstrap interval and sign-flip p (points)."""
    if not vals:
        return None
    by = collections.defaultdict(list)
    for t, v in vals:
        by[t].append(v)
    tasks = sorted(by)
    sums = np.array([sum(by[t]) for t in tasks], float)
    cnt = np.array([len(by[t]) for t in tasks], float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(tasks), size=(NB, len(tasks)))
    boot = 100 * sums[idx].sum(1) / cnt[idx].sum(1)
    lo, hi = np.quantile(boot, [0.025, 0.975])
    flips = rng.choice([-1.0, 1.0], size=(NB, len(tasks)))
    p = (int((np.abs((flips * sums).sum(1)) >= abs(sums.sum()) - 1e-12).sum()) + 1) / (NB + 1)
    return dict(n=int(cnt.sum()), tasks=len(tasks), diff=float(100 * sums.sum() / cnt.sum()), lo=float(lo), hi=float(hi), p_task=p)


def table(md, title, C, seed, eq=False):
    S = [stat(p, seed + i) for i, (_, p) in enumerate(C)]
    hp = iter(holm([s["p_task"] for s in S if s]))
    md += ["", f"**{title}**", "", "| first vs second | pairs | second | first | difference (task-level 95%) | p | Holm |" + (" 90% interval, within ±5? |" if eq else ""),
           "|---|---|---|---|---|---|---|" + ("---|" if eq else "")]
    out = {}
    for i, ((name, p), s) in enumerate(zip(C, S)):
        if not s:
            md.append(f"| {name} | 0 | - | - | - | - | - |" + (" - |" if eq else ""))
            continue
        q = next(hp)
        e = round12.tost(p, seed + 500 + i) if eq else None
        ec = f" [{e['lo90']:+.1f}, {e['hi90']:+.1f}] {'yes' if e['equivalent'] else 'no'} |" if e else ""
        md.append(f"| {name} | {s['n']} | {s['ref']:.1f} | {s['new']:.1f} | {fmt(s)} | {s['p_task']:.3g} | {q:.3g} |{ec}")
        out[name] = dict(s, holm=q, tost=e)
    return out


# ---------------------------------------------------------------- H
def family_h(new, old, errors, md):
    B = "pi05_libero"
    T = lambda m: B if m == "base" else B + "+" + m  # noqa: E731
    modes = PLAN["pi05"]["reference_modes"]
    md += ["## H. Reference cells: V100 (this round) against A100", ""]
    C = [(f"{m}: V100 vs A100", pairs2(new, old, T(m))) for m in modes]
    res = table(md, f"{CAM}, paired by (suite, task, state); Holm over {len(modes)}", C, 1300, eq=True)
    done = [n for n, _ in C if n in res]
    ok = len(done) == len(modes) and all(res[n]["tost"]["equivalent"] for n in done)
    if len(done) < len(modes):
        verdict = "INCOMPLETE: not every reference mode has paired episodes in both sources."
    elif ok:
        verdict = "Every difference lies within ±5 points (90% interval): the round-12 pi0.5 comparisons stand as reported."
    else:
        bad = [n.split(":")[0] for n in done if not res[n]["tost"]["equivalent"]]
        verdict = ("Not every difference lies within ±5 points (" + ", ".join(bad) + "): round 12 F, C and S for pi0.5 are recomputed "
                   "against the V100 reference cells below, and both versions are to be reported.")
    md += ["", f"**Reading (plan rule):** {verdict}"]
    out = dict(comparisons=res, all_within_margin=bool(ok), verdict=verdict)
    if not ok and len(done) == len(modes):
        merged = dict(old)
        merged.update({k: v for k, v in new.items() if k[0].startswith(B)})
        md += ["", "### Round 12 for pi0.5, recomputed with the V100 reference cells (yaw +45° reference cells replaced; pitch +20° unchanged)", ""]
        out["round12_recomputed"] = round12.one(merged, errors, md, B)
    return out


# ---------------------------------------------------------------- Z
def shapley(v):
    """v: dict subset string -> value (scalar or array). Returns dict zone -> phi."""
    phi = {}
    for z in ZONES:
        tot = 0
        for order in itertools.permutations(ZONES):
            before = "".join(c for c in ZONES if c in order[:order.index(z)])
            with_z = "".join(c for c in ZONES if c in before + z)
            tot = tot + (v[with_z] - v[before])
        phi[z] = tot / 6.0
    return phi


def zone_tags(B, base):
    t = {S: f"{B}+{base}+xz{S}" for S in SUBSETS[1:-1]}
    t[""] = f"{B}+{base}"
    t["rob"] = f"{B}+depth+xgt"
    return t


def family_z(rows, md, B, base, seed):
    tags = zone_tags(B, base)
    name = {"": "none (base cell)", "rob": "all (true view)"}
    md += ["", f"### Zones on `{base}`", "", "| zones with true colour | success % (episodes) |", "|---|---|"]
    cells = {S: rate(rows, tags[S], [CAM]) for S in SUBSETS}
    for S in SUBSETS:
        md.append(f"| {name.get(S, S)} | {cell(cells[S])} |")
    res = dict(cells={S or "empty": cells[S] for S in SUBSETS})
    # zone area and wrong-pixel share, from the zone cells' own records
    area, wrong = {}, {}
    for z in ZONES:
        a = [r["warp"][f"z_frac_{z}"] for (t, s, c, task, ep), r in rows.items()
             if t in tags.values() and c == CAM and ep in EPS and isinstance(r.get("warp"), dict) and f"z_frac_{z}" in r["warp"]]
        w = [r["warp"][f"z_wrong_{z}"] for (t, s, c, task, ep), r in rows.items()
             if t in tags.values() and c == CAM and ep in EPS and isinstance(r.get("warp"), dict) and f"z_wrong_{z}" in r["warp"]]
        area[z] = float(np.mean(a)) if a else None
        wrong[z] = float(np.mean(w)) if w else None
    res["zone_area"], res["zone_wrong_share"] = area, wrong
    # Z1-Z3
    C = [(f"Z{i + 1} v({z}) - v(none)", pairs(rows, tags[z], tags[""], [CAM])) for i, z in enumerate(ZONES)]
    res["Z1-3"] = table(md, "One zone correct against none (Holm over Z1–Z3)", C, seed)
    # joint episode set
    keys = None
    for S in SUBSETS:
        k = {(s, task, ep) for (t, s, c, task, ep) in rows if t == tags[S] and c == CAM and ep in EPS}
        keys = k if keys is None else keys & k
    keys = sorted(keys or [])
    res["joint_episodes"] = len(keys)
    if not keys:
        md += ["", "Shapley: no episode has all 8 cells."]
        return res
    X = np.array([[float(bool(rows[(tags[S], s, CAM, task, ep)]["success"])) for S in SUBSETS] for (s, task, ep) in keys])
    tk = [(s, task) for (s, task, ep) in keys]
    col = {S: i for i, S in enumerate(SUBSETS)}
    # Z4 interactions
    md += ["", "**Z4. Interactions** (gain of the first zone when the second is already correct, minus its gain alone; not Holm-corrected)", "",
           "| pair | episodes | interaction (task-level 95%) | p |", "|---|---|---|---|"]
    res["Z4"] = {}
    for i, (a, b) in enumerate((("r", "o"), ("r", "b"), ("o", "b"))):
        ab = "".join(c for c in ZONES if c in a + b)
        d = (X[:, col[ab]] - X[:, col[b]]) - (X[:, col[a]] - X[:, col[""]])
        s = contrast(list(zip(tk, d)), seed + 50 + i)
        md.append(f"| {a} given {b} | {s['n']} | {s['diff']:+.1f} [{s['lo']:+.1f}, {s['hi']:+.1f}] | {s['p_task']:.3g} |")
        res["Z4"][f"{a}|{b}"] = s
    # Shapley with joint task-level bootstrap
    tasks = sorted(set(tk))
    ti = {t: i for i, t in enumerate(tasks)}
    sums = np.zeros((len(tasks), len(SUBSETS)))
    cnt = np.zeros(len(tasks))
    for t, x in zip(tk, X):
        sums[ti[t]] += x
        cnt[ti[t]] += 1
    rng = np.random.default_rng(seed + 100)
    idx = rng.integers(0, len(tasks), size=(NB, len(tasks)))
    V = 100 * sums[idx].sum(1) / cnt[idx].sum(1)[:, None]
    v0 = 100 * X.mean(0)
    phi = shapley({S: v0[col[S]] for S in SUBSETS})
    phib = shapley({S: V[:, col[S]] for S in SUBSETS})
    tot, totb = v0[col["rob"]] - v0[col[""]], V[:, col["rob"]] - V[:, col[""]]
    tlo, thi = np.quantile(totb, [0.025, 0.975])
    md += ["", f"**Shapley attribution** over {len(keys)} episodes with all 8 cells. Loss to recover v(all) − v(none) = {tot:+.1f} [{tlo:+.1f}, {thi:+.1f}] points.", "",
           "| zone | mean area | wrong-pixel share in zone | Shapley value, points (95%) | share of the loss (95%) | points per 1% of image area |", "|---|---|---|---|---|---|"]
    valid = totb > 1e-9
    sh = {}
    for z, nm in zip(ZONES, ("robot", "objects of interest", "rest")):
        lo, hi = np.quantile(phib[z], [0.025, 0.975])
        share = phi[z] / tot if tot > 1e-9 else None
        slo, shi = (np.quantile(phib[z][valid] / totb[valid], [0.025, 0.975]) if valid.sum() > NB / 2 else (None, None))
        eff = phi[z] / (100 * area[z]) if area[z] else None
        sh[z] = dict(phi=float(phi[z]), lo=float(lo), hi=float(hi), share=None if share is None else float(share),
                     share_lo=None if slo is None else float(slo), share_hi=None if shi is None else float(shi), area=area[z], per_area_pct=eff)
        f = lambda x, p="{:.2f}": "-" if x is None else p.format(x)  # noqa: E731
        md.append(f"| {nm} | {f(area[z], '{:.3f}')} | {f(wrong[z], '{:.3f}')} | {phi[z]:+.1f} [{lo:+.1f}, {hi:+.1f}] | "
                  + (f"{share:.2f} [{slo:.2f}, {shi:.2f}]" if share is not None and slo is not None else "-") + f" | {f(eff, '{:+.2f}')} |")
    res["shapley"] = dict(zones=sh, total=float(tot), total_lo=float(tlo), total_hi=float(thi), bootstrap_valid=float(valid.mean()))
    if tlo <= 0:
        reading = "The loss itself is not separated from zero (interval includes 0): shares are not interpretable for this base."
    else:
        carry = [nm for z, nm in zip(ZONES, ("robot", "objects of interest", "rest")) if sh[z]["share_lo"] is not None and sh[z]["share_lo"] > THIRD]
        incl = all(sh[z]["share_lo"] is not None and sh[z]["share_lo"] <= THIRD <= sh[z]["share_hi"] for z in ZONES)
        reading = ("Carries the loss (share interval above one third): " + ", ".join(carry) + "." if carry
                   else "No zone carries it: all three share intervals include one third." if incl
                   else "No zone has a share interval above one third; at least one lies below one third.")
    md += ["", f"**Reading (plan rule):** {reading}"]
    res["reading"] = reading
    return res


# ---------------------------------------------------------------- K
def auroc(pos, neg):
    if not pos or not neg:
        return None
    a = np.array(pos)[:, None]
    b = np.array(neg)[None, :]
    return float(((a > b).sum() + 0.5 * (a == b).sum()) / (len(pos) * len(neg)))


def family_k(rows, md):
    B = "openvla_oft"
    bases = PLAN["oft"]["consensus_bases"]
    T = lambda m: B + "+" + m  # noqa: E731
    md += ["## K. Consensus over 3 depth captures (OpenVLA-OFT)", "", "| base | single capture | depth fusion (xk3d) | action median (xk3a) |", "|---|---|---|---|"]
    res = dict(cells={})
    for b in bases:
        c = dict(single=rate(rows, T(b), [CAM]), xk3d=rate(rows, T(b + "+xk3d"), [CAM]), xk3a=rate(rows, T(b + "+xk3a"), [CAM]))
        res["cells"][b] = c
        md.append(f"| {b} | {cell(c['single'])} | {cell(c['xk3d'])} | {cell(c['xk3a'])} |")
    spec = [("K1 action median vs single", "+xk3a", ""), ("K2 action median vs depth fusion", "+xk3a", "+xk3d"), ("K3 depth fusion vs single", "+xk3d", "")]
    pooled = [(f"{n}, pooled over {len(bases)} bases", sum((pairs(rows, T(b + x), T(b + y), [CAM]) for b in bases), [])) for n, x, y in spec]
    res["pooled"] = table(md, "Pooled tests (Holm over K1–K3)", pooled, 1400)
    each = [(f"{n.split()[0]} {b}", pairs(rows, T(b + x), T(b + y), [CAM])) for n, x, y in spec for b in bases]
    res["each"] = table(md, "Each base (descriptive; Holm over the 12 shown for reference)", each, 1430)
    g = {n.split()[0]: res["pooled"].get(f"{n}, pooled over {len(bases)} bases") for n, _, _ in spec}
    pos = lambda s: bool(s and s["diff"] > 0 and s["holm"] < 0.05)  # noqa: E731
    full = all(s and s["n"] == 200 * len(bases) for s in g.values())
    if not all(g.values()):
        reading = "INCOMPLETE: a pooled comparison has no paired episodes."
    elif pos(g["K2"]):
        reading = "K2 pooled is positive with Holm p < 0.05: the action consensus is worth its 3x inference cost."
    elif pos(g["K3"]):
        reading = "K3 is positive and K2 is not: the gain comes from the extra depth data; plain depth fusion is the recommendation."
    elif not pos(g["K1"]):
        reading = "Neither K1 nor K3 is positive: more captures do not help OpenVLA-OFT."
    else:
        reading = "K1 is positive, K2 and K3 are not: the plan's rules do not assign this case; report the three tests without a recommendation."
    if all(g.values()) and not full:
        reading += " (Pooled comparisons are not complete: fewer than 200 pairs per base.)"
    md += ["", f"**Reading (plan rule):** {reading}"]
    res["reading"] = reading
    # descriptive: member disagreement and failure
    md += ["", "**Descriptive: member disagreement (k_dis) in the action-median cells, by outcome**", "",
           "| base | episodes | k_dis, success | k_dis, failure | AUROC for failure | share of queries with split gripper sign |", "|---|---|---|---|---|---|"]
    res["k_dis"] = {}
    allp, alln = [], []
    for b in bases + ["all"]:
        if b == "all":
            fail, succ, grip = allp, alln, None
        else:
            rs = [r for (t, s, c, task, ep), r in rows.items() if t == T(b + "+xk3a") and c == CAM and ep in EPS and "k_dis" in (r.get("warp") or {})]
            fail = [r["warp"]["k_dis"] for r in rs if not r["success"]]
            succ = [r["warp"]["k_dis"] for r in rs if r["success"]]
            grip = float(np.mean([r["warp"].get("k_grip", 0.0) for r in rs])) if rs else None
            allp += fail
            alln += succ
        a = auroc(fail, succ)
        m = lambda v: f"{np.mean(v):.4f}" if v else "-"  # noqa: E731
        md.append(f"| {b} | {len(fail) + len(succ)} | {m(succ)} | {m(fail)} | {'-' if a is None else f'{a:.3f}'} | {'-' if grip is None else f'{grip:.3f}'} |")
        res["k_dis"][b] = dict(n_fail=len(fail), n_success=len(succ), auroc=a, grip_split=grip)
    md += ["", "Not tested. One earlier study found action disagreement a weak failure signal for OpenVLA (arXiv 2606.29699; known from a search summary only)."]
    fus = {}
    for b in bases:
        rs = [r["warp"] for (t, s, c, task, ep), r in rows.items() if t == T(b + "+xk3d") and c == CAM and ep in EPS and "k_zrel" in (r.get("warp") or {})]
        if rs:
            fus[b] = dict(unmeasured=float(np.mean([w["k_unmeasured"] for w in rs])), zrel_median=float(np.mean([w["k_zrel"] for w in rs])))
    if fus:
        md += ["", "Fused depth (xk3d): " + "; ".join(f"{b}: unmeasured share {v['unmeasured']:.4f}, median relative depth error {v['zrel_median']:.4f}" for b, v in fus.items())]
    res["fusion"] = fus
    return res


def main(src, refs, out_dir):
    new, enew = load([src])
    old, eold = load(refs) if refs else ({}, collections.Counter())
    errors = collections.Counter(eold)
    errors.update(enew)
    rows = dict(old)
    rows.update(new)                                # this round's cells replace older ones (plan, family H, note)
    md = ["# Round 13: hardware check, zone attribution, consensus over depth captures", "",
          f"Round-13 source: {Path(src).name}", f"Older sources: {', '.join(Path(s).name for s in refs) or 'none'}", "",
          "Plan fixed before the episodes ran (round13_plan.json, round13_SEAL.sha256). One camera (yaw +45°), initial states 0–4 used before: exploratory.", ""]
    res = {}
    has = lambda B, tok: any(k[0].startswith(B + "+") and tok in k[0] for k in new)  # noqa: E731
    if any(k[0].startswith("pi05_libero") for k in new):
        md += ["# pi05_libero", ""]
        res["pi05_libero"] = dict(H=family_h(new, old, errors, md))
        if has("pi05_libero", "+xz"):
            md += ["", "## Z. Zone attribution (reference cells of this round, V100)"]
            res["pi05_libero"]["Z"] = {b: family_z(rows, md, "pi05_libero", b, 1500 + 200 * i) for i, b in enumerate(PLAN["pi05"]["zone_bases"])}
        md.append("")
    if any(k[0].startswith("openvla_oft") for k in new):
        md += ["# openvla_oft", ""]
        res["openvla_oft"] = {}
        if has("openvla_oft", "+xz"):
            md += ["## Z. Zone attribution (base and true-view cells from the older sources)"]
            res["openvla_oft"]["Z"] = {b: family_z(rows, md, "openvla_oft", b, 2500 + 200 * i) for i, b in enumerate(PLAN["oft"]["zone_bases"])}
            md.append("")
        if has("openvla_oft", "+xk3"):
            res["openvla_oft"]["K"] = family_k(rows, md)
        md.append("")
    xerr = {k: v for k, v in enew.items() if v}
    md += ["## Episodes lost to errors (round-13 source)", "", json.dumps(xerr, ensure_ascii=False) if xerr else "None."]
    res["errors_round13_source"] = xerr
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "round13_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out_dir / "round13_summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    args = sys.argv[1:]
    out = HERE
    if "--out" in args:
        i = args.index("--out")
        out = Path(args[i + 1])
        del args[i:i + 2]
    refs = []
    if "--ref" in args:
        i = args.index("--ref")
        refs = args[i + 1:]
        del args[i:]
    assert len(args) == 1, __doc__
    main(args[0], refs, out)
