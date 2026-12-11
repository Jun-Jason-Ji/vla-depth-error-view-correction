"""First look (exploratory, not pre-specified): does the share of planar-filled pixels predict success of the forward warp?
Cell-level weighted logistic fit per policy, leave-one-camera-out."""
import json, re
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent
cells = json.load(open(H / "cells.json"))
FWD = re.compile(r"^depth(\+(dn|sn|dh|ds)\d+)*$")          # single-pixel forward warp with planar fill, any synthetic depth error
def fit(X, y, n, it=200):
    w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w)); g = X.T @ (n * (y - p)); Hs = (X * (n * p * (1 - p))[:, None]).T @ X + 1e-6 * np.eye(len(w))
        w = w + np.linalg.solve(Hs, g)
    return w
out = {}
for pol in ("pi05_libero", "openvla_oft"):
    C = [c for c in cells if c["policy"] == pol and FWD.match(c["mode"]) and "plane_frac" in c and c["n"] >= 100]
    if not C: continue
    cams = sorted({c["camera"] for c in C})
    f = np.array([c["plane_frac"] for c in C]); y = np.array([c["success"] for c in C]); n = np.array([c["n"] for c in C], float)
    cam = np.array([c["camera"] for c in C])
    X = np.c_[np.ones(len(C)), f]
    w = fit(X, y, n)
    pred = np.zeros(len(C)); base = np.zeros(len(C))
    for k in cams:
        tr = cam != k
        if tr.sum() < 3: pred[~tr] = np.nan; continue
        wk = fit(X[tr], y[tr], n[tr]); pred[~tr] = 1 / (1 + np.exp(-X[~tr] @ wk)); base[~tr] = np.average(y[tr], weights=n[tr])
    ok = ~np.isnan(pred)
    r = np.corrcoef(f, y)[0, 1]
    out[pol] = {"cells": len(C), "cameras": len(cams), "episodes": int(n.sum()), "slope_logit_per_10pt": round(float(w[1]) / 10, 3),
                "pearson_r": round(float(r), 3), "loco_mae_pt": round(float(100 * np.average(abs(pred - y)[ok], weights=n[ok])), 1),
                "loco_mae_constant_pt": round(float(100 * np.average(abs(base - y)[ok], weights=n[ok])), 1),
                "plane_frac_range": [round(float(f.min()), 3), round(float(f.max()), 3)], "success_range": [round(float(y.min()), 3), round(float(y.max()), 3)]}
    noisy = [(c["camera"], c["mode"], round(c["plane_frac"], 3), round(c["success"], 3), c["n"]) for c in C if c["mode"] != "depth"]
    print(pol, json.dumps(out[pol])); [print("   ", x) for x in sorted(noisy)[:14]]
json.dump(out, open(H / "fit1.json", "w"), indent=1)
