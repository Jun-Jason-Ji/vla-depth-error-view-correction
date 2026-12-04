"""论文表格里的数字（按任务的区间）。先运行 audit_2026-12-01_load.py 生成 flat.json，再在同一目录运行本脚本。"""
import json, sys, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import round8
round8.BOOT = 10000
D = {}
for k, v in json.load(open("flat.json")).items():
    t, s, c, task, ep = k.split("|"); D[(t, s, c, int(task), int(ep))] = {"success": v[0]}
B = "pi05_libero"; T = lambda m: B + "+" + m if m else B
def P(new, ref, cams, eps=None):
    out = []
    for (t, s, c, task, ep), r in D.items():
        if t != new or c not in cams or (eps and ep not in eps): continue
        b = D.get((ref, s, c, task, ep))
        if b: out.append(((s, task), int(r["success"]), int(b["success"])))
    return out
def S(new, ref, cams, seed=1, eps=None):
    return round8.stat(P(new, ref, cams, eps), seed)
def f(s): return f"{s['diff']:+.1f} [{s['lo']:+.1f}, {s['hi']:+.1f}]"
C13 = round8.C13
print("== T1 per camera: n base old new | new-base | new-old")
for c in C13 + [C13]:
    cams = c if isinstance(c, list) else [c]
    a, b = S(T("depth+rwo"), B, cams), S(T("depth+rwo"), T("depth"), cams)
    print(f"{'pooled' if isinstance(c, list) else c} & {a['n']} & {a['ref']:.1f} & {b['ref']:.1f} & {a['new']:.1f} & {f(a)} & {f(b)} \\\\")
print("== baseline all cams")
for c in ['nominal','yaw-10','yaw+10','right+5','dolly+15'] + C13:
    v = [r["success"] for (t,s,cc,task,ep), r in D.items() if t == B and cc == c and ep < 5]; print(c, f"{100*sum(v)/len(v):.1f}", len(v))
print("== T2 old warp + error vs old warp clean (eps 0-4), yaw+45 | pitch+20; and vs base")
E5 = set(range(5))
for m in ["erot2","erot5","erot10","etr2","etr5","dn1","dn3","dh10","dh30","ds2","ds5","dsc5","dscm5","dsc10","dn1+med","dn3+med","dh30+fill"]:
    row = [m]
    for c in ("yaw+45", "pitch+20"):
        s = S(T("depth+" + m), T("depth"), [c], eps=E5)
        row.append(f"{s['new']:.1f} & {f(s)}" if s else "-")
    print(" & ".join(row), "\\\\")
print("== T3 new warp + noise vs new clean (eps0-4) and old equivalents")
for c in ("yaw+20","yaw+30","yaw+45","yaw+60","pitch+20"):
    row = [c]
    for m in ("dn1", "dn3"):
        o, n, nb = S(T(f"depth+{m}"), T("depth"), [c], eps=E5), S(T(f"depth+{m}+rwo"), T("depth+rwo"), [c], eps=E5), S(T(f"depth+{m}+rwo"), B, [c], eps=E5)
        row += [f(o), f(n), f(nb)]
    print(" & ".join(row), "\\\\")
for c in ("yaw+45", "pitch+20"):
    for m in ("dn5+rwo", "dh30+rwo", "erot2+etr2+dn1+dh10+rwo", "erot2+etr2+dn1+dh10", "mono", "monoA", "mono+rwo"):
        s, sb = S(T("depth+" + m), T("depth+rwo") if "rwo" in m else T("depth"), [c], eps=E5), S(T("depth+" + m), B, [c], eps=E5)
        print(c, m, "vs clean same warp:", f(s), "| vs base:", f(sb), f"rate {s['new']:.1f}")
print("== gate & plane & blind vs base")
for m, c in [("gate","nominal"),("gate","yaw+30"),("gatelift","nominal"),("gatelift","yaw+30"),("plane","yaw+30"),("blindA","nominal"),("blindW","nominal")]:
    s = S(T(m), B, [c]); print(m, c, s["n"], f"{s['ref']:.1f}->{s['new']:.1f}", f(s), f"{s['won']}/{s['lost']}")
s = S(T("r2"), B, ['nominal','pitch+20','yaw+30','yaw+45','yaw+60','yaw-45','yaw-60']); print("r2", s["n"], s["won"], s["lost"], f(s))
