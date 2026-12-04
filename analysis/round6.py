"""第六轮（eval_plan6）结果分析：抗噪声的校正画面（rwo / rw）对比旧搬法。

    python -I vla_analysis/round6.py <结果包.tar.gz 或 results/eval 目录> [更多来源 ...]

结果包是累积的（含前五轮），读数据和配对统计沿用 round3.py / round4.py。旧搬法的同样设置在第三、四、五轮里，
同一相机、同一回合配对（深度噪声、缺失、标定误差的随机数只由 (种子, 任务, 回合) 决定，新旧搬法抽到的一样）。
输出 vla_analysis/round6_report.md 和 round6_summary.json。

1. 无误差深度：新搬法（rwo）对旧搬法、对基线，13 个偏移相机逐个看，再合起来。
2. 深度误差下：新搬法加误差对新搬法无误差（还剩多少）、对旧搬法加同样误差（好了多少）、对基线。
3. 偏移大小 × 逐像素噪声：旧搬法掉多少、新搬法掉多少。
4. 拆开看：不加遮挡检查（rw）对 rwo。
5. 单目深度用新搬法：对旧搬法的单目深度、对基线。
6. 画面来源比例（直接搬到 / 补空隙 / 用平面结果补 / 被挡）和失败类型。
"""
import collections
import json
import math
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import round3  # noqa: E402
from round3 import BASE, SUITES, KIND_CN, kind, mcnemar_p, rate, load  # noqa: E402
from round4 import paired_ref, fmt, fail_kinds  # noqa: E402

CAMS = ["yaw-60", "yaw-45", "yaw-30", "yaw-20", "yaw+20", "yaw+30", "yaw+45", "yaw+60",
        "pitch-10", "pitch+10", "pitch+20", "right+10", "dolly+30"]
ERRS = [("dn1", "逐像素噪声 1%"), ("dn3", "逐像素噪声 3%"), ("dn5", "逐像素噪声 5%"), ("dh30", "缺失 30%"),
        ("erot2+etr2+dn1+dh10", "组合：朝向 2° + 位置 2 cm + 噪声 1% + 缺失 10%")]


def T(mode):
    return f"{BASE}+{mode}" if mode else BASE


def has(rows, tag):
    return any(k[0] == tag for k in rows)


def pooled(rows, tag, ref, cams):
    """多个相机合起来的配对：救回、弄坏相加，再算净差和区间。"""
    n = w = l = b = nw = 0
    for cam in cams:
        p = paired_ref(rows, tag, ref, cam)
        if p:
            n, w, l, b, nw = n + p["n"], w + p["won"], l + p["lost"], b + p["base"], nw + p["new"]
    if not n:
        return None
    d = (w - l) / n
    se = math.sqrt(max(w + l - (w - l) ** 2 / n, 0)) / n
    return dict(n=n, base=b, new=nw, won=w, lost=l, diff_pt=100 * d,
                ci_pt=[100 * (d - 1.96 * se), 100 * (d + 1.96 * se)], p=mcnemar_p(w, l))


def cmp(p):
    return f"{p['won']}/{p['lost']}，{fmt(p)}，p={p['p']:.3g}" if p else "-"


def wstat(rows, tag, cam):
    acc = collections.defaultdict(list)
    for (t, s, c, task, ep), r in rows.items():
        if t == tag and c == cam and r.get("warp"):
            for k, v in r["warp"].items():
                if isinstance(v, (int, float)):
                    acc[k].append(v)
    return {k: statistics.fmean(v) for k, v in acc.items()}


def frac(w, k):
    return f"{100 * w[k]:.0f}%" if k in w else "-"


def main(sources):
    rows, errors = load(sources)
    new_errors = {t: n for t, n in errors.items() if "rw" in t}
    md = ["# 第六轮结果分析：抗噪声的校正画面", "", f"来源：{', '.join(str(s) for s in sources)}", "",
          f"有效回合 {len(rows)}（含前五轮）；第六轮新方式的回合 {sum(1 for k in rows if '+rw' in k[0])}；"
          f"第六轮出错不计的记录 {sum(new_errors.values())}{'（' + str(new_errors) + '）' if new_errors else ''}", ""]
    summary = dict(episodes=len(rows), errors_r6=new_errors)
    DEPTH, RWO, RW = T("depth"), T("depth+rwo"), T("depth+rw")

    # 1. 无误差深度
    md += ["## 1. 无误差深度：新搬法（rwo）对旧搬法", "",
           "| 相机 | 回合 | 基线 | 旧搬法 | 新搬法 | 新对旧：救回/弄坏，净差（95%区间），p | 新对基线 | 旧对基线 |",
           "|---|---|---|---|---|---|---|---|"]
    s1 = {}
    for cam in CAMS:
        vo = paired_ref(rows, RWO, DEPTH, cam)
        vb = paired_ref(rows, RWO, BASE, cam)
        ob = paired_ref(rows, DEPTH, BASE, cam)
        if not vb:
            continue
        s1[cam] = dict(vs_old=vo, vs_base=vb, old_vs_base=ob)
        md.append(f"| {cam} | {vb['n']} | {rate(vb['base'], vb['n'])} | {rate(vo['base'], vo['n']) if vo else '-'} | "
                  f"{rate(vb['new'], vb['n'])} | {cmp(vo)} | {fmt(vb)} | {fmt(ob) if ob else '-'} |")
    allo, allb = pooled(rows, RWO, DEPTH, CAMS), pooled(rows, RWO, BASE, CAMS)
    allob = pooled(rows, DEPTH, BASE, CAMS)
    if allb:
        md.append(f"| **13 个相机合计** | {allb['n']} | {rate(allb['base'], allb['n'])} | "
                  f"{rate(allo['base'], allo['n']) if allo else '-'} | {rate(allb['new'], allb['n'])} | {cmp(allo)} | "
                  f"{fmt(allb)} | {fmt(allob) if allob else '-'} |")
        s1["pooled"] = dict(vs_old=allo, vs_base=allb, old_vs_base=allob)
        if allob and allob["diff_pt"] > 0:
            md += ["", f"收回的偏移损失：旧搬法比基线 {allob['diff_pt']:+.1f}，新搬法比基线 {allb['diff_pt']:+.1f}"
                       f"（合计 {allb['n']} 个配对回合）。"]
    md.append("")
    summary["clean"] = s1

    # 2. 深度误差下
    md += ["## 2. 深度误差下：新搬法还剩多少、比旧搬法好多少", "",
           "| 相机 | 误差 | 回合 | 成功率（新） | 新加误差对新无误差 | 旧加误差对旧无误差 | 新对旧（同样误差） | 新加误差对基线 |",
           "|---|---|---|---|---|---|---|---|"]
    s2 = {}
    for cam in ("yaw+45", "pitch+20"):
        for e, cn in ERRS:
            tn, to = T(f"depth+{e}+rwo"), T(f"depth+{e}")
            vb = paired_ref(rows, tn, BASE, cam)
            if not vb:
                continue
            vn = paired_ref(rows, tn, RWO, cam)
            vo = paired_ref(rows, to, DEPTH, cam)
            vx = paired_ref(rows, tn, to, cam)
            s2[f"{cam}|{e}"] = dict(new_vs_newclean=vn, old_vs_oldclean=vo, new_vs_old=vx, vs_base=vb)
            md.append(f"| {cam} | {cn} | {vb['n']} | {rate(vb['new'], vb['n'])} | {cmp(vn)} | {cmp(vo)} | {cmp(vx)} | {fmt(vb)} |")
    md += ["", "第二列对比的“新无误差”只用 0–4 号回合配对（误差行每格 200 个回合）。旧搬法的误差行来自第四、五轮。", ""]
    summary["errors"] = s2

    # 3. 偏移大小 × 噪声
    md += ["## 3. 偏移大小 × 逐像素噪声：掉多少（对同搬法的无误差）", "",
           "| 相机 | 噪声 1%：旧 | 噪声 1%：新 | 噪声 3%：旧 | 噪声 3%：新 |", "|---|---|---|---|---|"]
    s3 = {}
    for cam in ("yaw+20", "yaw+30", "yaw+45", "yaw+60", "pitch+20"):
        cells = []
        for e in ("dn1", "dn3"):
            vo = paired_ref(rows, T(f"depth+{e}"), DEPTH, cam)
            vn = paired_ref(rows, T(f"depth+{e}+rwo"), RWO, cam)
            s3[f"{cam}|{e}"] = dict(old=vo, new=vn)
            cells += [f"{fmt(vo)}（p={vo['p']:.2g}）" if vo else "-", f"{fmt(vn)}（p={vn['p']:.2g}）" if vn else "-"]
        md.append(f"| {cam} | " + " | ".join(cells) + " |")
    md.append("")
    summary["sweep"] = s3

    # 4. 拆开看
    md += ["## 4. 拆开看：不加遮挡检查（rw）对 rwo", "", "| 相机 | 深度 | 回合 | rw | rwo | rw 对 rwo | rw 对旧搬法 |",
           "|---|---|---|---|---|---|---|"]
    s4 = {}
    for cam in ("yaw+45", "pitch+20"):
        for e, cn in (("", "无误差"), ("dn3", "噪声 3%")):
            tw = T(f"depth+{e + '+' if e else ''}rw")
            tn = T(f"depth+{e + '+' if e else ''}rwo")
            to = T(f"depth+{e}") if e else DEPTH
            v = paired_ref(rows, tw, tn, cam)
            vo = paired_ref(rows, tw, to, cam)
            if not v:
                continue
            s4[f"{cam}|{e or 'clean'}"] = dict(rw_vs_rwo=v, rw_vs_old=vo)
            md.append(f"| {cam} | {cn} | {v['n']} | {rate(v['new'], v['n'])} | {rate(v['base'], v['n'])} | {cmp(v)} | {cmp(vo)} |")
    md.append("")
    summary["ablation"] = s4

    # 5. 单目深度
    md += ["## 5. 单目深度用新搬法", "", "| 相机 | 回合 | 成功率 | 对旧搬法的单目深度 | 对基线 | 对新搬法无误差深度 |", "|---|---|---|---|---|---|"]
    s5 = {}
    for cam in ("yaw+45", "pitch+20"):
        tm = T("depth+mono+rwo")
        vb = paired_ref(rows, tm, BASE, cam)
        if not vb:
            continue
        vo = paired_ref(rows, tm, T("depth+mono"), cam)
        vn = paired_ref(rows, tm, RWO, cam)
        s5[cam] = dict(vs_old_mono=vo, vs_base=vb, vs_rwo=vn)
        md.append(f"| {cam} | {vb['n']} | {rate(vb['new'], vb['n'])} | {cmp(vo)} | {fmt(vb)} | {cmp(vn)} |")
    md.append("")
    summary["mono"] = s5

    # 6. 画面来源和失败类型
    md += ["## 6. 校正画面的来源（每帧平均）", "",
           "| 相机 | 方式 | 直接搬到 | 补空隙 | 用平面结果补 | 被挡后补 | 像素误差中位 |", "|---|---|---|---|---|---|---|"]
    s6 = {}
    for cam in ("yaw+20", "yaw+30", "yaw+45", "yaw+60", "pitch+20"):
        for mode in ("depth+rwo", "depth+rw", "depth+dn1+rwo", "depth+dn3+rwo", "depth+dn5+rwo", "depth+dh30+rwo",
                     "depth+dn3+rw", "depth+mono+rwo"):
            w = wstat(rows, T(mode), cam)
            if not w:
                continue
            s6[f"{cam}|{mode}"] = w
            md.append(f"| {cam} | {mode} | {frac(w, 'hit_frac')} | {frac(w, 'crack_frac')} | {frac(w, 'plane_frac')} | "
                      f"{frac(w, 'occ_frac')} | {w['px_med']:.1f} |" if "px_med" in w else
                      f"| {cam} | {mode} | {frac(w, 'hit_frac')} | {frac(w, 'crack_frac')} | {frac(w, 'plane_frac')} | "
                      f"{frac(w, 'occ_frac')} | - |")
    md.append("")
    summary["warp"] = s6

    kinds = list(KIND_CN)
    md += ["## 7. 失败类型（和基线同一批回合）", "",
           "| 相机 | 方式 | 失败数 | " + " | ".join(KIND_CN[k] for k in kinds) + " |",
           "|---|---|---|" + "---|" * len(kinds)]
    for cam in ("yaw+45", "pitch+20"):
        keys = [(s, task, ep) for (t, s, c, task, ep) in rows if t == RWO and c == cam]
        for tag, name in ((BASE, "基线"), (DEPTH, "旧搬法"), (RWO, "新搬法"), (T("depth+dn3"), "旧搬法 + 噪声 3%"),
                          (T("depth+dn3+rwo"), "新搬法 + 噪声 3%")):
            c = fail_kinds(rows, tag, cam, keys if "dn3" not in tag else
                           [k for k in keys if k[2] < 5])
            if sum(c.values()):
                md.append(f"| {cam} | {name} | {sum(c.values())} | " + " | ".join(str(c.get(k, 0)) for k in kinds) + " |")
    md.append("")

    out = HERE / "round6_report.md"
    out.write_text("\n".join(md), encoding="utf-8")
    (HERE / "round6_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(md))
    print(f"\n写好：{out}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(sys.argv[1:])
