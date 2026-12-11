"""Frozen test of "share of wrong pixels" as the predictor of OpenVLA-OFT success (written before the measurements finished).

    py -3.14 -I vla_analysis/wrongpix_20261209/frozen_test.py <round-12 archive>

Image measurements: out/*.jsonl of wrongpix.py (scripted arm motion, no policy; 8 tasks x 12 frames per cell).
Training cells: every OFT cell of cells.json (records up to round 11) that has a measurement; the uncorrected cells use
the r_* values of their camera, the unmoved camera without correction is 0. Test cells: (camera, mode) absent from cells.json.
Coefficients come from the training cells only. Models, all fixed here:
  M1  logit = a + b * d_wrong                       (primary)
  M2  logit = a + b * d_wrong + c * d_wrong_rob
  M3  logit = a + b * d_mad
  P   logit = a + b * plane_frac on forward+planar-fill cells: the 12-08 model, for reference (x by the rule of oos_r12_oft.py)
Baselines: training mean; the old exact-depth cell of the same camera and warp family.
Disclosure: the round-12 success rates were already known when the predictor was chosen; only the coefficients are blind to them.
"""
import collections, glob, json, re, sys
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H.parent))
import round3  # noqa: E402
POL = "openvla_oft"
FWD = re.compile(r"^depth(\+(dn|sn|dh|ds)\d+)*$")
KEYS = ("d_wrong", "d_wrong_rob", "d_mad", "r_wrong", "r_wrong_rob", "r_mad", "d_rob")


def fit(X, y, n, it=300):
    w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w)); g = X.T @ (n * (y - p)); Hs = (X * (n * p * (1 - p))[:, None]).T @ X + 1e-6 * np.eye(len(w))
        w = w + np.linalg.solve(Hs, g)
    return w


# ---- image measurements
meas = collections.defaultdict(lambda: collections.defaultdict(list))
for f in glob.glob(str(H / "out" / "*.jsonl")):
    for line in open(f, encoding="utf-8"):
        r = json.loads(line)
        if r.get("error") is not None or "warp" not in r: continue
        for k in KEYS:
            if k in r["warp"]: meas[(r["camera"], r["mode"])][k].append(r["warp"][k])
        meas[(r["camera"], r["mode"])]["task"].append((r["suite"], r["task_id"]))
M = {k: {q: float(np.mean(v[q])) for q in KEYS if v[q]} | {"tasks": len(set(v["task"]))} for k, v in meas.items()}
raw = collections.defaultdict(lambda: collections.defaultdict(list))
for (cam, mode), v in M.items():
    for q in ("r_wrong", "r_wrong_rob", "r_mad"): raw[cam][q].append(v[q])
RAW = {cam: {q.replace("r_", "d_"): float(np.mean(v[q])) for q in v} for cam, v in raw.items()}
RAW["nominal"] = dict(d_wrong=0.0, d_wrong_rob=0.0, d_mad=0.0)


def feat(cam, mode):
    if mode == "": return RAW.get(cam)
    return M.get((cam, mode))


# ---- success cells
old = [c for c in json.load(open(H.parent / "model_20261208" / "cells.json")) if c["policy"] == POL]
oldkey = {(c["camera"], c["mode"]): c for c in old}
rows, _ = round3.load(sys.argv[1:])
agg = collections.defaultdict(lambda: collections.defaultdict(list))
for (tag, suite, cam, task, ep), r in rows.items():
    pol, _, mode = tag.partition("+")
    if pol != POL or (cam, mode) in oldkey: continue
    agg[(cam, mode)]["succ"].append(bool(r["success"])); agg[(cam, mode)]["task"].append((suite, task))
    for k in ("plane_frac", "m_mask_frac"):
        if k in (r.get("warp") or {}): agg[(cam, mode)][k].append(r["warp"][k])


def family(mode):
    t = mode.split("+")
    if "xms50" in t or "xmc50" in t: return "B"
    if "xinp" in t or "xbf" in t: return "C"
    if "xoga" in t: return "E"
    if "rwo" in t: return "D"
    return "A" if FWD.match(mode) else "?"


train = [(c, feat(c["camera"], c["mode"])) for c in old if c["n"] >= 100]
missing = sorted((c["camera"], c["mode"]) for c, f in train if f is None)
train = [(c, f) for c, f in train if f is not None]
y = np.array([c["success"] for c, _ in train]); n = np.array([c["n"] for c, _ in train], float); cam = np.array([c["camera"] for c, _ in train])
MODELS = {"M1": ("d_wrong",), "M2": ("d_wrong", "d_wrong_rob"), "M3": ("d_mad",)}
X = {m: np.c_[np.ones(len(train)), [[f[k] for k in ks] for _, f in train]] for m, ks in MODELS.items()}
W = {m: fit(X[m], y, n) for m in MODELS}
mean_tr = float(np.average(y, weights=n))
sig = lambda z: 1 / (1 + np.exp(-z))  # noqa: E731
res = dict(policy=POL, training=dict(cells=len(train), episodes=int(n.sum()), cameras=len(set(cam)), mean=mean_tr, without_measurement=missing), models={})
print(f"training: {len(train)} cells, {int(n.sum())} episodes, {len(set(cam))} cameras, mean {100*mean_tr:.1f}; cells without a measurement: {len(missing)}")
for m, ks in MODELS.items():
    pred = np.full(len(train), np.nan); base = np.zeros(len(train))
    for k in sorted(set(cam)):
        tr = cam != k
        pred[~tr] = sig(X[m][~tr] @ fit(X[m][tr], y[tr], n[tr])); base[~tr] = np.average(y[tr], weights=n[tr])
    fitted = sig(X[m] @ W[m])
    res["models"][m] = dict(vars=ks, coef=[float(v) for v in W[m]], r=float(np.corrcoef(X[m][:, 1], y)[0, 1]),
                            insample_mae=float(100 * np.average(abs(fitted - y), weights=n)),
                            loco_mae=float(100 * np.average(abs(pred - y), weights=n)), loco_mae_constant=float(100 * np.average(abs(base - y), weights=n)))
    d = res["models"][m]
    print(f"  {m} {'+'.join(ks):22s} coef {np.round(W[m], 2)}  r({ks[0]},success) {d['r']:+.2f}  in-sample MAE {d['insample_mae']:.1f}  leave-one-camera-out MAE {d['loco_mae']:.1f} (constant {d['loco_mae_constant']:.1f})")
# reference: the 12-08 plane_frac model
trP = [c for c in old if FWD.match(c["mode"]) and "plane_frac" in c and c["n"] >= 100]
wP = fit(np.c_[np.ones(len(trP)), [c["plane_frac"] for c in trP]], np.array([c["success"] for c in trP]), np.array([c["n"] for c in trP], float))

out = []
for (cm, mode), c in sorted(agg.items()):
    fam = family(mode); f = feat(cm, mode)
    if fam == "?" or f is None: continue
    nn = len(c["succ"]); s = sum(c["succ"]) / nn
    by = collections.defaultdict(list)
    for t, v in zip(c["task"], c["succ"]): by[t].append(v)
    T = list(by); rng = np.random.default_rng(1209); idx = rng.integers(0, len(T), size=(5000, len(T)))
    ss = np.array([sum(by[t]) for t in T], float); cc = np.array([len(by[t]) for t in T], float)
    lo, hi = np.quantile(ss[idx].sum(1) / cc[idx].sum(1), [0.025, 0.975])
    xP = float(np.mean(c["m_mask_frac"])) if fam == "B" else (0.0 if fam in "C" else float(np.mean(c["plane_frac"])))
    o = dict(family=fam, camera=cm, mode=mode, n=nn, observed=s, lo95=float(lo), hi95=float(hi), **{k: f[k] for k in ("d_wrong", "d_wrong_rob", "d_mad")},
             P=float(sig(wP[0] + wP[1] * xP)), mean=mean_tr,
             exact=oldkey.get((cm, "depth+rwo" if fam == "D" else ("depth+xgt" if fam == "B" else "depth")), {}).get("success"))
    for m, ks in MODELS.items():
        o[m] = float(sig(W[m][0] + sum(W[m][i + 1] * f[k] for i, k in enumerate(ks))))
    out.append(o)
PRED = ("M1", "M2", "M3", "P", "mean", "exact")
print("\nfam camera    mode              wrong  rob    obs [95%]             " + "  ".join(f"{p:>5s}" for p in PRED))
summ = {}
for fam in "ABCDE":
    R = [o for o in out if o["family"] == fam]
    if not R: continue
    for o in R:
        print(f" {fam}  {o['camera']:9s} {o['mode']:16s} {o['d_wrong']:.3f} {o['d_wrong_rob']:.3f}  {100*o['observed']:5.1f} [{100*o['lo95']:4.1f}, {100*o['hi95']:4.1f}]  "
              + "  ".join("    -" if o[p] is None else f"{100*o[p]:5.1f}{'' if o['lo95'] <= o[p] <= o['hi95'] else '*'}"[:6].rjust(5) for p in PRED))
    summ[fam] = {p: dict(mae=float(100 * np.mean([abs(o[p] - o["observed"]) for o in R if o[p] is not None])),
                         inside=int(sum(o["lo95"] <= o[p] <= o["hi95"] for o in R if o[p] is not None))) for p in PRED if any(o[p] is not None for o in R)}
    print(f"    -> {fam} ({len(R)} cells) MAE: " + ", ".join(f"{p} {v['mae']:.1f} ({v['inside']} in)" for p, v in summ[fam].items()))
summ["all"] = {p: dict(mae=float(100 * np.mean([abs(o[p] - o["observed"]) for o in out if o[p] is not None])),
                       inside=int(sum(o["lo95"] <= o[p] <= o["hi95"] for o in out if o[p] is not None)), cells=sum(o[p] is not None for o in out)) for p in PRED}
print(f"\nALL {len(out)} new cells, MAE: " + ", ".join(f"{p} {v['mae']:.1f} ({v['inside']}/{v['cells']} in)" for p, v in summ["all"].items()))
print("(* = prediction outside the task-level 95% interval of the observed rate)")
res.update(cells=out, summary=summ, raw_by_camera=RAW)
json.dump(res, open(H / "frozen_test.json", "w"), indent=1)
