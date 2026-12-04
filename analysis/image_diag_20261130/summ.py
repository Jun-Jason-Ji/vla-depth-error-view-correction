"""汇总 diag.jsonl，并检验哪个画面指标能对上第四、五轮实测的成功率变化（对无误差校正的净差，旧搬法）。
    python -I summ.py <diag.jsonl>"""
import collections
import json
import sys

rows = [json.loads(x) for x in open(sys.argv[1], encoding="utf-8")]
cell = collections.defaultdict(list)
for r in rows:
    cell[(r["cam"], r["var"], r["method"])].append(r)
mean = lambda v: sum(v) / len(v) if v else float("nan")
f = lambda c, k: mean([r[k] for r in c if r.get(k) is not None])
cams = ["yaw+20", "yaw+30", "yaw+45", "yaw+60", "pitch+20"]
vars_ = [v for v in dict.fromkeys(r["var"] for r in rows) if v not in ("raw", "plane", "G")]

# 实测：对无误差校正的净差（百分点），第四轮 0–4 号回合 / 第五轮
MEASURED = {
    ("yaw+45", "erot5"): -4, ("yaw+45", "etr5"): -2.5, ("yaw+45", "dn1"): -26.5, ("yaw+45", "dn3"): -34,
    ("yaw+45", "dh30"): -26, ("yaw+45", "combo"): -35.5, ("yaw+45", "dn1+med"): -6, ("yaw+45", "dn3+med"): -30.5,
    ("yaw+45", "dh30+fill"): -8, ("yaw+45", "ds5"): -6.5, ("yaw+45", "dsc10"): 5, ("yaw+45", "dscm5"): -6.5,
    ("pitch+20", "erot5"): 0.5, ("pitch+20", "etr5"): 2, ("pitch+20", "dn1"): -2.5, ("pitch+20", "dn3"): -3,
    ("pitch+20", "dh30"): -5, ("pitch+20", "combo"): -6, ("pitch+20", "dn1+med"): 1, ("pitch+20", "dn3+med"): -3.5,
    ("pitch+20", "dh30+fill"): 1.5, ("pitch+20", "ds5"): -2.5, ("pitch+20", "dsc10"): 2, ("pitch+20", "dscm5"): 2,
    ("yaw+20", "dn1"): -4, ("yaw+20", "dn3"): -11, ("yaw+30", "dn1"): -15.5, ("yaw+30", "dn3"): -33,
    ("yaw+60", "dn1"): -8.5, ("yaw+60", "dn3"): -14.5,
}


def rank(v):
    o = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(x, y):
    rx, ry = rank(x), rank(y)
    mx, my = mean(rx), mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else float("nan")


print(f"scenes per cell: {len(cell[('yaw+45', 'clean', 'old')])}")
for cam in cams:
    g = f(cell[(cam, "G", "-")], "hf")
    print(f"\n== {cam}   真画面 hf {g:.2f}；raw mae_obj {f(cell[(cam, 'raw', '-')], 'mae_obj'):.1f}  plane {f(cell[(cam, 'plane', '-')], 'mae_obj'):.1f}")
    print(f"{'误差':10s} | {'旧 obj':>6s} {'hf':>5s} {'平面':>5s} | {'rw obj':>6s} {'hf':>5s} {'平面':>5s} | {'rwo obj':>7s} {'hf':>5s} {'挡':>5s} | 实测")
    for v in vars_:
        o, w, wo = (cell[(cam, v, m)] for m in ("old", "rw", "rwo"))
        meas = MEASURED.get((cam, v), "")
        print(f"{v:10s} | {f(o, 'mae_obj'):6.1f} {f(o, 'hf'):5.2f} {f(o, 'plane'):5.2f} | {f(w, 'mae_obj'):6.1f} {f(w, 'hf'):5.2f} "
              f"{f(w, 'plane'):5.2f} | {f(wo, 'mae_obj'):7.1f} {f(wo, 'hf'):5.2f} {f(wo, 'occ'):5.3f} | {meas}")

print("\n== 哪个指标对得上实测的成功率变化（旧搬法，各指标减去同相机无误差校正的值；秩相关越接近 -1 越好）")
keys = [k for k in MEASURED if cell[(k[0], k[1], "old")]]
y = [MEASURED[k] for k in keys]
for name, key in (("颜色差(桌面以上)", "mae_obj"), ("颜色差(全图)", "mae"), ("杂点 hf", "hf"), ("平面补的比例", "plane"),
                  ("像素误差中位", "px_med")):
    x = [f(cell[(c, v, "old")], key) - f(cell[(c, "clean", "old")], key) for c, v in keys]
    print(f"{name:14s} 秩相关 {spearman(x, y):+.2f}  (n={len(keys)})")
