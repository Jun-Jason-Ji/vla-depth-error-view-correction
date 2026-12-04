"""见 audit_2026-12-01_load.py。读当前目录的 flat.json。"""
import json, collections, math, random
D = {tuple(k.split("|")): v[0] for k, v in json.load(open("flat.json")).items()}
B = "pi05_libero"; SU = ["libero_spatial","libero_object","libero_goal","libero_10"]
def T(m): return B + ("+" + m if m else "")
def mcn(w, l):
    n = w + l
    if n == 0: return 1.0
    k = min(w, l); return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)
def pairs(new, ref, cams=None, suites=None, eps=None):
    out = []
    for (t, s, c, task, ep), v in D.items():
        if t != new or (cams and c not in cams) or (suites and s not in suites) or (eps and int(ep) not in eps): continue
        b = D.get((ref, s, c, task, ep))
        if b is None: continue
        out.append(((s, task), c, int(v), int(b)))
    return out
def stat(P, boot=4000, seed=1):
    n = len(P); w = sum(1 for _,_,a,b in P if a and not b); l = sum(1 for _,_,a,b in P if b and not a)
    d = (w - l) / n; se = math.sqrt(max(w + l - (w - l) ** 2 / n, 0)) / n
    by = collections.defaultdict(list)
    for cl, _, a, b in P: by[cl].append(a - b)
    cls = list(by); rnd = random.Random(seed); bs = []
    for _ in range(boot):
        tot = cnt = 0
        for _ in cls:
            x = by[rnd.choice(cls)]; tot += sum(x); cnt += len(x)
        bs.append(tot / cnt)
    bs.sort()
    # sign-flip permutation at task-cluster level
    sums = [sum(x) for x in by.values()]; obs = abs(sum(sums)); ge = 0
    for _ in range(boot):
        if abs(sum(s if rnd.random() < .5 else -s for s in sums)) >= obs: ge += 1
    return dict(n=n, new=100*sum(a for *_,a,b in P)/n, ref=100*sum(b for *_,a,b in P)/n, w=w, l=l, d=100*d,
                ci=(100*(d-1.96*se), 100*(d+1.96*se)), cci=(100*bs[int(.025*boot)], 100*bs[int(.975*boot)]),
                p=mcn(w, l), pc=(ge+1)/(boot+1), k=len(cls))
def show(name, P):
    if not P: print(name, "NO DATA"); return None
    s = stat(P)
    print(f"{name:46s} n={s['n']:4d} {s['ref']:5.1f}->{s['new']:5.1f} {s['w']:3d}/{s['l']:3d} d={s['d']:+5.1f} "
          f"epCI({s['ci'][0]:+5.1f},{s['ci'][1]:+5.1f}) taskCI({s['cci'][0]:+5.1f},{s['cci'][1]:+5.1f}) p={s['p']:.2g} p_task={s['pc']:.2g}")
    return s
cams13 = ['yaw-60','yaw-45','yaw-30','yaw-20','yaw+20','yaw+30','yaw+45','yaw+60','pitch-10','pitch+10','pitch+20','right+10','dolly+30']
print("== pooled 13 cams")
show("new(rwo) vs base", pairs(T("depth+rwo"), B, cams13))
show("old(depth) vs base", pairs(T("depth"), B, cams13))
show("new vs old", pairs(T("depth+rwo"), T("depth"), cams13))
print("== by suite, new vs base / new vs old")
for s in SU:
    show(f"new vs base {s}", pairs(T("depth+rwo"), B, cams13, [s]))
    show(f"new vs old  {s}", pairs(T("depth+rwo"), T("depth"), cams13, [s]))
print("== per cam with Holm (new vs base, old vs base, new vs old)")
for nm, new, ref in (("new-base", T("depth+rwo"), B), ("old-base", T("depth"), B), ("new-old", T("depth+rwo"), T("depth"))):
    res = [(c, stat(pairs(new, ref, [c]), boot=2000)) for c in cams13]
    order = sorted(res, key=lambda x: x[1]["p"]); m = len(order); run = 0; holm = {}
    for i, (c, s) in enumerate(order):
        run = max(run, min(1, (m - i) * s["p"])); holm[c] = run
    print(nm, "sig raw:", sum(s["p"] < .05 for _, s in res), "sig Holm:", sum(h < .05 for h in holm.values()),
          "sig task-perm:", sum(s["pc"] < .05 for _, s in res))
    for c, s in res:
        print(f"   {c:9s} n={s['n']} d={s['d']:+5.1f} epCI({s['ci'][0]:+5.1f},{s['ci'][1]:+5.1f}) taskCI({s['cci'][0]:+5.1f},{s['cci'][1]:+5.1f}) p={s['p']:.2g} holm={holm[c]:.2g} p_task={s['pc']:.2g}")
print("== episodes 0-4 vs 5-9 (new vs old; new vs base)")
for c in ("yaw+45", "pitch+20"):
    for e in ((0,1,2,3,4), (5,6,7,8,9)):
        show(f"{c} ep{e[0]}-{e[-1]} new vs old", pairs(T("depth+rwo"), T("depth"), [c], eps=e))
        show(f"{c} ep{e[0]}-{e[-1]} new vs base", pairs(T("depth+rwo"), B, [c], eps=e))
print("== residual gap to nominal")
nom = [v for (t,s,c,task,ep), v in D.items() if t == B and c == "nominal"]
print("nominal base", 100*sum(nom)/len(nom), len(nom))
for s in SU:
    nb = [v for (t,s2,c,task,ep), v in D.items() if t == B and c == "nominal" and s2 == s]
    nw = [v for (t,s2,c,task,ep), v in D.items() if t == T("depth+rwo") and s2 == s]
    bs = [v for (t,s2,c,task,ep), v in D.items() if t == B and s2 == s and c in cams13 and (T("depth+rwo"),s2,c,task,ep) in D]
    print(f"  {s}: nominal {100*sum(nb)/len(nb):.1f}  shifted base {100*sum(bs)/len(bs):.1f}  shifted+new {100*sum(nw)/len(nw):.1f} (n={len(nw)})")
print("== task concentration (new vs base pooled)")
P = pairs(T("depth+rwo"), B, cams13); by = collections.Counter()
for cl, _, a, b in P: by[cl] += a - b
tot = sum(by.values()); top = by.most_common()
print("net", tot, "tasks>0:", sum(v > 0 for v in by.values()), "==0:", sum(v == 0 for v in by.values()), "<0:", sum(v < 0 for v in by.values()))
print("top5", top[:5], "share", sum(v for _, v in top[:5]) / tot); print("bottom5", top[-5:])
print("== calibration-at-nominal controls (old warp) & noise")
for m in ("depth+erot2", "depth+erot5", "depth+etr2"):
    show(f"nominal {m} vs base", pairs(T(m), B, ["nominal"]))
for c in ("yaw+20","yaw+30","yaw+45","yaw+60","pitch+20"):
    for m in ("depth+dn1+rwo","depth+dn3+rwo"):
        show(f"{c} {m} vs base", pairs(T(m), B, [c]))
show("yaw+45 dn5+rwo vs base", pairs(T("depth+dn5+rwo"), B, ["yaw+45"]))
show("yaw+45 combo+rwo vs base", pairs(T("depth+erot2+etr2+dn1+dh10+rwo"), B, ["yaw+45"]))
show("pitch+20 combo+rwo vs base", pairs(T("depth+erot2+etr2+dn1+dh10+rwo"), B, ["pitch+20"]))
print("== repeat baseline r2 vs base pooled")
show("r2 vs base", pairs(T("r2"), B))
print("== blind controls")
for m in ("blindA","blindW"):
    for c in ("nominal","yaw+45"): show(f"{c} {m} vs base", pairs(T(m), B, [c]))
print("== small shifts baseline")
for c in ('nominal','yaw-10','yaw+10','right+5','dolly+15'):
    v = [x for (t,s,cc,task,ep), x in D.items() if t == B and cc == c]; print(f"  {c}: {100*sum(v)/len(v):.1f} (n={len(v)})")
