"""Out-of-sample check of the 12-08 dose-response fit (fit1.py) on round-12 OpenVLA-OFT cells.

    py -3.14 -I vla_analysis/model_20261208/oos_r12_oft.py <round-12 archive>

The model is frozen: logit(success) = a + b * x, fitted on cells.json (written 2026-12-08 01:22, before any round-12
episode ran) with the forward warp + planar fill cells only, x = share of planar-filled pixels. Nothing is refitted here.
A cell is "new" if its (camera, mode) is absent from cells.json. x for a new cell is fixed by rule, before looking at success:
  A  forward warp, planar fill (depth+sn1):            x = plane_frac                       (inside the fitted family)
  B  true view with part replaced (xms50 / xmc50):     x = m_mask_frac                      (transfer to another image family)
  C  forward warp, holes filled (xinp / xbf):          x = 0 (no planar-filled pixel left)  (tests "area of planar fill is all")
  D  backward warp (depth+sn1+rwo):                    x = plane_frac                       (transfer to the other warp)
Baselines: the training mean; and "exact" = the old exact-depth cell of the same camera and warp family.
"""
import collections, json, re, sys
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H.parent))
import round3  # noqa: E402
POL = "openvla_oft"
FWD = re.compile(r"^depth(\+(dn|sn|dh|ds)\d+)*$")


def fit(X, y, n, it=200):
    w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w)); g = X.T @ (n * (y - p)); Hs = (X * (n * p * (1 - p))[:, None]).T @ X + 1e-6 * np.eye(len(w))
        w = w + np.linalg.solve(Hs, g)
    return w


old = [c for c in json.load(open(H / "cells.json")) if c["policy"] == POL]
tr = [c for c in old if FWD.match(c["mode"]) and "plane_frac" in c and c["n"] >= 100]
f = np.array([c["plane_frac"] for c in tr]); y = np.array([c["success"] for c in tr]); n = np.array([c["n"] for c in tr], float)
w = fit(np.c_[np.ones(len(tr)), f], y, n)
frozen = json.load(open(H / "fit1.json"))[POL]
assert abs(w[1] / 10 - frozen["slope_logit_per_10pt"]) < 5e-4, (w, frozen)
mean_tr = float(np.average(y, weights=n))
pred = lambda x: float(1 / (1 + np.exp(-(w[0] + w[1] * x))))  # noqa: E731
oldkey = {(c["camera"], c["mode"]): c for c in old}

rows, _ = round3.load(sys.argv[1:])
agg = collections.defaultdict(lambda: collections.defaultdict(list))
for (tag, suite, cam, task, ep), r in rows.items():
    pol, _, mode = tag.partition("+")
    if pol != POL: continue
    c = agg[(cam, mode)]
    c["succ"].append(bool(r["success"])); c["task"].append((suite, task))
    for k, v in (r.get("warp") or {}).items():
        if isinstance(v, (int, float)): c[k].append(v)


def rule(mode):
    t = mode.split("+")
    if "xms50" in t or "xmc50" in t: return "B", "m_mask_frac"
    if "xinp" in t or "xbf" in t: return "C", None
    if "xoga" in t: return None, None          # true colour on part of the transferred pixels: outside what the model describes
    if "rwo" in t: return "D", "plane_frac"
    if FWD.match(mode): return "A", "plane_frac"
    return None, None


out, lines = [], []
for (cam, mode), c in sorted(agg.items()):
    if (cam, mode) in oldkey: continue
    fam, key = rule(mode)
    if fam is None: continue
    nn = len(c["succ"]); s = sum(c["succ"]) / nn
    x = 0.0 if key is None else float(np.mean(c[key]))
    # task-level bootstrap of the observed rate
    by = collections.defaultdict(list)
    for t, v in zip(c["task"], c["succ"]): by[t].append(v)
    T = list(by); rng = np.random.default_rng(1208)
    idx = rng.integers(0, len(T), size=(5000, len(T)))
    ss = np.array([sum(by[t]) for t in T], float); cc = np.array([len(by[t]) for t in T], float)
    lo, hi = np.quantile(ss[idx].sum(1) / cc[idx].sum(1), [0.025, 0.975])
    ex_mode = "depth+rwo" if fam == "D" else ("depth+xgt" if fam == "B" else "depth")
    ex = oldkey.get((cam, ex_mode), {}).get("success")
    p = pred(x)
    out.append(dict(family=fam, camera=cam, mode=mode, n=nn, x=round(x, 4), observed=round(s, 4), lo95=round(float(lo), 4), hi95=round(float(hi), 4),
                    predicted=round(p, 4), in_interval=bool(lo <= p <= hi), base_mean=round(mean_tr, 4), base_exact=ex,
                    x_in_fitted_range=bool(f.min() <= x <= f.max())))
print(f"frozen fit: logit = {w[0]:.3f} {w[1]:+.3f} x ; {len(tr)} cells, x in [{f.min():.3f}, {f.max():.3f}], training mean {100*mean_tr:.1f}")
print("fam camera    mode              x      obs [95%]            pred   err  | mean-err exact-err  in-range")
summ = {}
for fam in "ABCD":
    R = [o for o in out if o["family"] == fam]
    if not R: continue
    for o in R:
        ee = "" if o["base_exact"] is None else f"{100*(o['base_exact']-o['observed']):+6.1f}"
        print(f" {fam}  {o['camera']:9s} {o['mode']:16s} {o['x']:.3f}  {100*o['observed']:5.1f} [{100*o['lo95']:.1f}, {100*o['hi95']:.1f}]  {100*o['predicted']:5.1f} {100*(o['predicted']-o['observed']):+6.1f} | "
              f"{100*(o['base_mean']-o['observed']):+6.1f}   {ee:>6s}   {'yes' if o['x_in_fitted_range'] else 'no'}{'' if o['in_interval'] else '  MISS'}")
    mae = lambda k: round(float(np.mean([abs(o[k] - o["observed"]) for o in R if o[k] is not None])) * 100, 1)  # noqa: E731
    summ[fam] = dict(cells=len(R), mae_model=mae("predicted"), mae_mean=mae("base_mean"), mae_exact=mae("base_exact") if any(o["base_exact"] is not None for o in R) else None,
                     inside_95=sum(o["in_interval"] for o in R))
    print(f"    -> {fam}: MAE model {summ[fam]['mae_model']}, training mean {summ[fam]['mae_mean']}, exact-depth cell {summ[fam]['mae_exact']}; prediction inside the 95% interval in {summ[fam]['inside_95']}/{len(R)}")
json.dump(dict(policy=POL, frozen=dict(a=float(w[0]), b=float(w[1]), cells=len(tr), x_range=[float(f.min()), float(f.max())]), cells=out, summary=summ),
          open(H / "oos_r12_oft.json", "w"), indent=1)
