"""Frozen test of "action deviation" as the predictor of success (written 2026-12-09, before any measurement on a real model).

    py -3.14 -I vla_analysis/actdev_20261209/frozen_actdev.py <oft|pi05> <actdev results .tar.gz> <round-12 archive> [--out DIR]

Measurement (libero_eval_a.py; 4 suites x tasks 0 and 5 x initial state 0 per cell): the episode is driven by the policy's
actions on the true training view; at every query the policy is also asked on the corrected image of the cell.
  a_dev   mean Euclidean distance between the two motion commands (6 dimensions) over the steps that would be executed
  a_grip  share of queries in which the gripper command differs
  a_p90   90th percentile of the per-query distance within an episode
A cell's value is the mean over its 8 episodes. Uncorrected cells use the r_* values of their camera; the unmoved
camera without correction is 0.

Training cells: every cell of the policy in cells.json (records up to round 11) with >= 100 episodes and a measurement.
Test cells: the 18 (camera, mode) cells of round 12, absent from cells.json. Coefficients come from the training cells only.
Models, all fixed here:
  M1  logit(success) = a + b * a_dev                 (primary)
  M2  logit(success) = a + b * a_dev + c * a_grip
  M3  logit(success) = a + b * a_p90
Baselines: the training mean; the exact-depth cell of the same camera and warp family.
Reading rule, fixed here, per policy, on the test cells (MAE in percentage points; interval = task-level bootstrap 95%):
  SUPPORTED     M1 MAE <= min(MAE mean, MAE exact) - 3.0  and  M1 inside the interval in >= 12 of 18 cells
  NOT SUPPORTED M1 MAE >  min(MAE mean, MAE exact) - 1.0
  INCONCLUSIVE  otherwise
Disclosures: (1) the OpenVLA-OFT round-12 success rates were known when this was written; only the coefficients are blind.
(2) For pi0.5 the measurement and round 12 run on the V100 (software rendering, no native bf16); its training cells'
success rates come from the A100. (3) One earlier open-loop check (2026-12-03, OFT, yaw+60) found no per-frame difference
between two warps whose closed-loop success differed by 12 points: a known counter-example in one training cell.
"""
import collections, io, json, re, sys, tarfile
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H.parent))
import round3  # noqa: E402
args = sys.argv[1:]
OUT = H
if "--out" in args:
    i = args.index("--out"); OUT = Path(args[i + 1]); del args[i:i + 2]
PART, MEAS, ARCH = args[0], args[1], args[2:]
POL = {"oft": "openvla_oft", "pi05": "pi05_libero"}[PART]
CELLS = H.parent / "model_20261208" / "cells.json"
FWD = re.compile(r"^depth(\+(dn|sn|dh|ds)\d+)*$")
KEYS = ("a_dev", "a_grip", "a_p90")


def fit(X, y, n, it=300):
    w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w)); g = X.T @ (n * (y - p)); Hs = (X * (n * p * (1 - p))[:, None]).T @ X + 1e-6 * np.eye(len(w))
        w = w + np.linalg.solve(Hs, g)
    return w


# ---- measurements
meas = collections.defaultdict(lambda: collections.defaultdict(list)); raw = collections.defaultdict(lambda: collections.defaultdict(list))
drive = []; nrec = 0
with tarfile.open(MEAS) as tar:
    for m in tar:
        if not (m.name.startswith(f"work_{PART}/results/eval/") and m.name.endswith(".jsonl")): continue
        for line in io.TextIOWrapper(tar.extractfile(m), encoding="utf-8"):
            r = json.loads(line)
            if r.get("error") is not None or "a_dev" not in (r.get("warp") or {}): continue
            assert r["tag"].split("+")[0] == POL, r["tag"]
            w = r["warp"]; nrec += 1; drive.append(bool(r["success"]))
            for k in KEYS: meas[(r["camera"], r["mode"])][k].append(w[k])
            meas[(r["camera"], r["mode"])]["ep"].append((r["suite"], r["task_id"], r["episode"]))
            if "r_dev" in w:
                for k in KEYS: raw[r["camera"]][k].append(w[k.replace("a_", "r_")])
            if "z_dev" in w: raw[r["camera"]]["z_dev"].append(w["z_dev"])
for k, v in meas.items(): assert len(v["ep"]) == len(set(v["ep"])), ("duplicate episodes", k)
M = {k: {q: float(np.mean(v[q])) for q in KEYS} | {"episodes": len(v["ep"])} for k, v in meas.items()}
RAW = {cam: {q: float(np.mean(v[q])) for q in KEYS} for cam, v in raw.items()}
RAW["nominal"] = dict.fromkeys(KEYS, 0.0)
floor = float(np.mean([x for v in raw.values() for x in v["z_dev"]])) if any(v["z_dev"] for v in raw.values()) else None
print(f"{POL}: {nrec} measured episodes in {len(M)} cells ({min(v['episodes'] for v in M.values())}-{max(v['episodes'] for v in M.values())} per cell); "
      f"driving episodes succeeded {100*np.mean(drive):.1f}%; sampling-noise floor of a_dev {floor}")
feat = lambda cam, mode: RAW.get(cam) if mode == "" else M.get((cam, mode))  # noqa: E731

# ---- success cells
old = [c for c in json.load(open(CELLS)) if c["policy"] == POL]
oldkey = {(c["camera"], c["mode"]): c for c in old}
rows, _ = round3.load(ARCH)
agg = collections.defaultdict(lambda: collections.defaultdict(list))
for (tag, suite, cam, task, ep), r in rows.items():
    pol, _, mode = tag.partition("+")
    if pol != POL or (cam, mode) in oldkey: continue
    agg[(cam, mode)]["succ"].append(bool(r["success"])); agg[(cam, mode)]["task"].append((suite, task))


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
MODELS = {"M1": ("a_dev",), "M2": ("a_dev", "a_grip"), "M3": ("a_p90",)}
X = {m: np.c_[np.ones(len(train)), [[f[k] for k in ks] for _, f in train]] for m, ks in MODELS.items()}
W = {m: fit(X[m], y, n) for m in MODELS}
mean_tr = float(np.average(y, weights=n))
sig = lambda z: 1 / (1 + np.exp(-z))  # noqa: E731
res = dict(policy=POL, measurement=dict(episodes=nrec, cells=len(M), drive_success=float(np.mean(drive)), noise_floor=floor),
           training=dict(cells=len(train), episodes=int(n.sum()), cameras=len(set(cam)), mean=mean_tr, without_measurement=missing), models={})
print(f"training: {len(train)} cells, {int(n.sum())} episodes, {len(set(cam))} cameras, mean {100*mean_tr:.1f}; cells without a measurement: {len(missing)} {missing[:6]}")
for m, ks in MODELS.items():
    pred = np.full(len(train), np.nan); base = np.zeros(len(train))
    for k in sorted(set(cam)):
        tr = cam != k
        pred[~tr] = sig(X[m][~tr] @ fit(X[m][tr], y[tr], n[tr])); base[~tr] = np.average(y[tr], weights=n[tr])
    fitted = sig(X[m] @ W[m])
    res["models"][m] = d = dict(vars=ks, coef=[float(v) for v in W[m]], r=float(np.corrcoef(X[m][:, 1], y)[0, 1]),
                                insample_mae=float(100 * np.average(abs(fitted - y), weights=n)),
                                loco_mae=float(100 * np.average(abs(pred - y), weights=n)), loco_mae_constant=float(100 * np.average(abs(base - y), weights=n)))
    print(f"  {m} {'+'.join(ks):14s} coef {np.round(W[m], 2)}  r({ks[0]},success) {d['r']:+.2f}  in-sample MAE {d['insample_mae']:.1f}  leave-one-camera-out MAE {d['loco_mae']:.1f} (constant {d['loco_mae_constant']:.1f})")

out = []; nomeas = []
for (cm, mode), c in sorted(agg.items()):
    fam = family(mode); f = feat(cm, mode)
    if fam == "?": continue
    if f is None: nomeas.append((cm, mode)); continue
    nn = len(c["succ"]); s = sum(c["succ"]) / nn
    by = collections.defaultdict(list)
    for t, v in zip(c["task"], c["succ"]): by[t].append(v)
    T = list(by); rng = np.random.default_rng(1209); idx = rng.integers(0, len(T), size=(5000, len(T)))
    ss = np.array([sum(by[t]) for t in T], float); cc = np.array([len(by[t]) for t in T], float)
    lo, hi = np.quantile(ss[idx].sum(1) / cc[idx].sum(1), [0.025, 0.975])
    o = dict(family=fam, camera=cm, mode=mode, n=nn, observed=s, lo95=float(lo), hi95=float(hi), **{k: f[k] for k in KEYS}, mean=mean_tr,
             exact=oldkey.get((cm, "depth+rwo" if fam == "D" else ("depth+xgt" if fam == "B" else "depth")), {}).get("success"))
    for m, ks in MODELS.items():
        o[m] = float(sig(W[m][0] + sum(W[m][i + 1] * f[k] for i, k in enumerate(ks))))
    out.append(o)
PRED = ("M1", "M2", "M3", "mean", "exact")
print("\nfam camera    mode              a_dev  grip   obs [95%]             " + "  ".join(f"{p:>5s}" for p in PRED))
summ = {}
for fam in "ABCDE":
    R = [o for o in out if o["family"] == fam]
    if not R: continue
    for o in R:
        print(f" {fam}  {o['camera']:9s} {o['mode']:16s} {o['a_dev']:.3f} {o['a_grip']:.3f}  {100*o['observed']:5.1f} [{100*o['lo95']:4.1f}, {100*o['hi95']:4.1f}]  "
              + "  ".join("    -" if o[p] is None else (f"{100*o[p]:.1f}" + ("" if o["lo95"] <= o[p] <= o["hi95"] else "*")).rjust(6) for p in PRED))
    summ[fam] = {p: dict(mae=float(100 * np.mean([abs(o[p] - o["observed"]) for o in R if o[p] is not None])),
                         inside=int(sum(o["lo95"] <= o[p] <= o["hi95"] for o in R if o[p] is not None))) for p in PRED if any(o[p] is not None for o in R)}
    print(f"    -> {fam} ({len(R)} cells) MAE: " + ", ".join(f"{p} {v['mae']:.1f} ({v['inside']} in)" for p, v in summ[fam].items()))
summ["all"] = {p: dict(mae=float(100 * np.mean([abs(o[p] - o["observed"]) for o in out if o[p] is not None])),
                       inside=int(sum(o["lo95"] <= o[p] <= o["hi95"] for o in out if o[p] is not None)), cells=sum(o[p] is not None for o in out)) for p in PRED}
print(f"\nALL {len(out)} test cells (without a measurement: {nomeas}), MAE: " + ", ".join(f"{p} {v['mae']:.1f} ({v['inside']}/{v['cells']} in)" for p, v in summ["all"].items()))
print("(* = prediction outside the task-level 95% interval of the observed rate)")
a = summ["all"]; best = min(a["mean"]["mae"], a["exact"]["mae"])
if len(out) != 18 or nomeas: verdict = "INCOMPLETE (not all 18 test cells present)"
elif a["M1"]["mae"] <= best - 3.0 and a["M1"]["inside"] >= 12: verdict = "SUPPORTED"
elif a["M1"]["mae"] > best - 1.0: verdict = "NOT SUPPORTED"
else: verdict = "INCONCLUSIVE"
print(f"READING RULE: M1 MAE {a['M1']['mae']:.1f} vs best baseline {best:.1f}; inside {a['M1']['inside']}/{len(out)} -> {verdict}")
res.update(cells=out, summary=summ, raw_by_camera=RAW, verdict=verdict)
OUT.mkdir(parents=True, exist_ok=True)
json.dump(res, open(OUT / f"frozen_actdev_{PART}.json", "w"), indent=1)
