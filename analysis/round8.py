"""第八轮（确认实验）的分析。假设、检验和判定标准写在 round8_plan.json，跑数据之前封存，这里只照着算。

    python -I vla_analysis/round8.py <结果包.tar.gz 或 results/eval 目录> [更多来源 ...] [--out 目录]

和前几轮不同的地方：
  * 区间和 p 值按“任务”算（40 个任务是重抽样和置换的单位），不再把每个回合当成独立的
  * 预先指定的几个假设之间做 Holm 校正
输出默认写到 vla_analysis/round8_report.md、round8_summary.json；试运行（假数据）必须用 --out 指到别的目录。
"""
import collections
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from round3 import load, mcnemar_p  # noqa: E402

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "round8_plan.json").read_text(encoding="utf-8"))
C13, SMALL = PLAN["cameras_13"], PLAN["cameras_small"]
CONF = set(range(PLAN["confirm_episodes"][0], PLAN["confirm_episodes"][1] + 1))
BOOT = PLAN["resamples"]


def pairs(rows, new, ref, cams, eps):
    """(任务, 新方式是否成功, 参照是否成功)，同一相机、同一回合配对。"""
    out = []
    for (t, s, c, task, ep), r in rows.items():
        if t != new or c not in cams or ep not in eps:
            continue
        b = rows.get((ref, s, c, task, ep))
        if b is not None:
            out.append(((s, task), int(bool(r["success"])), int(bool(b["success"]))))
    return out


def stat(P, seed):
    n = len(P)
    if n == 0:
        return None
    w = sum(1 for _, a, b in P if a and not b)
    l = sum(1 for _, a, b in P if b and not a)
    by = collections.defaultdict(list)
    for cl, a, b in P:
        by[cl].append(a - b)
    cls = sorted(by)
    rnd = random.Random(seed)
    bs = []
    for _ in range(BOOT):                       # 按任务重抽样
        tot = cnt = 0
        for _ in cls:
            x = by[rnd.choice(cls)]
            tot += sum(x)
            cnt += len(x)
        bs.append(tot / cnt)
    bs.sort()
    sums = [sum(by[c]) for c in cls]
    obs, ge = abs(sum(sums)), 0
    for _ in range(BOOT):                       # 按任务翻转符号的置换检验（双侧）
        if abs(sum(s if rnd.random() < 0.5 else -s for s in sums)) >= obs:
            ge += 1
    return dict(n=n, tasks=len(cls), new=100 * sum(a for _, a, _ in P) / n, ref=100 * sum(b for _, _, b in P) / n,
                won=w, lost=l, diff=100 * (w - l) / n, lo=100 * bs[int(0.025 * BOOT)], hi=100 * bs[int(0.975 * BOOT) - 1],
                p_task=(ge + 1) / (BOOT + 1), p_mcnemar=mcnemar_p(w, l))


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    out, run = [None] * len(ps), 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - k) * ps[i]))
        out[i] = run
    return out


def fmt(s):
    return (f"{s['n']} | {s['ref']:.1f}% | {s['new']:.1f}% | {s['won']}/{s['lost']} | {s['diff']:+.1f}（{s['lo']:+.1f}～{s['hi']:+.1f}） | "
            f"{s['p_task']:.3g}")


def main(sources, out_dir):
    rows, errors = load(sources)
    md = ["# 第八轮结果分析：没用过的初始状态上的确认实验", "",
          f"来源：{', '.join(str(s) for s in sources)}", "",
          f"封存的计划：round8_plan.json（{PLAN['sealed_at']}）。区间和 p 值都按任务计算（{BOOT} 次重抽样 / 置换）。", ""]
    summary = {}
    for model in PLAN["models"]:
        T = lambda m: model + ("+" + m if m else "")  # noqa: E731
        if not any(k[0] == T("depth+rwo") and k[4] in CONF for k in rows):
            md += [f"## {model}：还没有确认回合的记录", ""]
            continue
        H = [("H1 新搬法 对 不校正（13 个相机）", pairs(rows, T("depth+rwo"), model, C13, CONF)),
             ("H2 新搬法 对 旧搬法（13 个相机）", pairs(rows, T("depth+rwo"), T("depth"), C13, CONF)),
             ("H3 新搬法 对 旧搬法（yaw+45、yaw+60）", pairs(rows, T("depth+rwo"), T("depth"), PLAN["cameras_large_yaw"], CONF))]
        S = [stat(P, i + 1) for i, (_, P) in enumerate(H)]
        expect = len(C13) * 40 * len(CONF)
        md += [f"## {model}", "", f"确认回合：第 {min(CONF)} 到 {max(CONF)} 号。H1 应有 {expect} 个配对，实际 {S[0]['n'] if S[0] else 0}。", "",
               "| 假设 | 配对 | 参照 | 新搬法 | 救回/弄坏 | 净差（按任务的 95% 区间） | p（按任务） | Holm 后 | 判定 |", "|---|---|---|---|---|---|---|---|---|"]
        hp = holm([s["p_task"] if s else 1.0 for s in S])
        res = {}
        complete = bool(S[0]) and S[0]["n"] >= 0.95 * expect      # 计划：不满 95% 不出判定
        for (name, _), s, h in zip(H, S, hp):
            if s is None:
                md.append(f"| {name} | 0 | - | - | - | - | - | - | 没有数据 |")
                continue
            ok = complete and h < PLAN["alpha"] and s["diff"] > 0
            verdict = ("支持" if ok else "不支持") if complete else "回合不满 95%，不出判定"
            md.append(f"| {name} | {fmt(s)} | {h:.3g} | {verdict} |")
            res[name[:2]] = dict(s, holm=h, supported=ok)
        # 对照：相机没动或只动一点
        small = pairs(rows, T("depth+rwo"), model, SMALL, set(range(5)))
        nom = pairs(rows, T(PLAN["nominal_mode"]), model, ["nominal"], set(range(5)))
        c1 = stat(small + nom, 11)
        md += ["", "| 对照 | 配对 | 不校正 | 新搬法 | 救回/弄坏 | 净差（按任务的 95% 区间） | p（按任务） | 判定 |", "|---|---|---|---|---|---|---|---|"]
        if c1:
            ok = c1["lo"] > -PLAN["noninferiority_margin_pt"]
            md.append(f"| C1 相机没动 + 4 个小偏移合计 | {fmt(c1)} | {'不变差（下限高于 −%g）' % PLAN['noninferiority_margin_pt'] if ok else '不能排除变差'} |")
            res["C1"] = dict(c1, noninferior=ok)
        for name, P, sd in [("相机没动（带 2°、2 cm 标定误差）", nom, 12)] + [(c, pairs(rows, T("depth+rwo"), model, [c], set(range(5))), 13 + i)
                                                                      for i, c in enumerate(SMALL)]:
            s = stat(P, sd)
            if s:
                md.append(f"| {name}（只作描述） | {fmt(s)} | - |")
        md += ["", "各相机（只作描述，不做判定）：", "", "| 相机 | 配对 | 不校正 | 旧搬法 | 新搬法 | 新对不校正（按任务区间） | 新对旧（按任务区间） |", "|---|---|---|---|---|---|---|"]
        for i, c in enumerate(C13):
            a, b = stat(pairs(rows, T("depth+rwo"), model, [c], CONF), 30 + i), stat(pairs(rows, T("depth+rwo"), T("depth"), [c], CONF), 60 + i)
            if a and b:
                md.append(f"| {c} | {a['n']} | {a['ref']:.1f}% | {b['ref']:.1f}% | {a['new']:.1f}% | {a['diff']:+.1f}（{a['lo']:+.1f}～{a['hi']:+.1f}） | "
                          f"{b['diff']:+.1f}（{b['lo']:+.1f}～{b['hi']:+.1f}） |")
        md.append("")
        summary[model] = res
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "round8_report.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    (out_dir / "round8_summary.json").write_text(json.dumps(dict(errors=dict(errors), results=summary), ensure_ascii=False, indent=1),
                                                 encoding="utf-8", newline="\n")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("\n".join(md))


if __name__ == "__main__":
    args = sys.argv[1:]
    out = HERE
    if "--out" in args:
        i = args.index("--out")
        out = Path(args[i + 1])
        del args[i:i + 2]
    if not args:
        raise SystemExit(__doc__)
    main(args, out)
