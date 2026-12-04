"""第四轮（eval_plan4）结果分析：标定误差下的深度校正、遮住一台相机。

    python -I vla_analysis/round4.py <结果包.tar.gz 或 results/eval 目录> [更多来源 ...]

读数据和配对统计沿用 round3.py。输出 vla_analysis/round4_report.md 和 round4_summary.json。

1. 标定误差曲线：每种误差（朝向 erot、位置 etr、深度噪声 dn、深度缺失 dh、组合）在 yaw+45 和 pitch+20 上，
   和同相机、同回合的“无误差深度校正”（第三轮 pi05_libero+depth）配对，也和不校正的基线配对。
   “保留的校正收益” = (该误差下成功率 − 基线) / (无误差校正 − 基线)。
2. 标准视角下故意给错标定（erot2 / erot5 / etr2）：本来不需要校正，看错标定会弄坏多少。
3. 遮住第三人称画面（blindA）或手腕画面（blindW），和基线配对。
"""
import collections
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import round3  # noqa: E402
from round3 import BASE, SUITES, SHORT, KIND_CN, kind, mcnemar_p, rate, load  # noqa: E402

DEPTH = f"{BASE}+depth"
ERR_CN = {"erot": "朝向误差 {}°", "etr": "位置误差 {} cm", "dn": "深度噪声 {}%", "dh": "深度缺失 {}%"}
ERR_ORDER = ["erot", "etr", "dn", "dh"]


def paired_ref(rows, tag, ref, cam, suites=SUITES):
    """tag 和 ref 在同一相机、同一回合上的配对（round3.paired 固定和基线比，这里可以换参照）。"""
    import math
    c = collections.Counter()
    for (t, s, c2, task, ep), r in rows.items():
        if t != tag or c2 != cam or s not in suites:
            continue
        b = rows.get((ref, s, cam, task, ep))
        if b is None:
            continue
        c["n"] += 1
        c["base"] += b["success"]
        c["new"] += r["success"]
        if b["success"] != r["success"]:
            c["won" if r["success"] else "lost"] += 1
    n, w, l = c["n"], c["won"], c["lost"]
    if not n:
        return None
    d = (w - l) / n
    se = math.sqrt(max(w + l - (w - l) ** 2 / n, 0)) / n
    return dict(n=n, base=c["base"], new=c["new"], won=w, lost=l, diff_pt=100 * d,
                ci_pt=[100 * (d - 1.96 * se), 100 * (d + 1.96 * se)], p=mcnemar_p(w, l))


def parse_err(mode):
    """'depth+erot2+etr2' -> [('erot', 2.0), ('etr', 2.0)]；不是标定误差的模式返回 None。"""
    parts = mode.split("+")
    if parts[0] != "depth" or len(parts) < 2:
        return None
    out = []
    for p in parts[1:]:
        m = re.fullmatch(r"(erot|etr|dn|dh)(\d+(?:p\d+)?)", p)
        if not m:
            return None
        out.append((m.group(1), float(m.group(2).replace("p", "."))))
    return out


def err_label(errs):
    return " + ".join(ERR_CN[k].format(f"{v:g}") for k, v in errs)


def err_sort(errs):
    return (len(errs), ERR_ORDER.index(errs[0][0]), errs[0][1])


def fmt(p):
    return f"{p['diff_pt']:+.1f}（{p['ci_pt'][0]:+.1f}～{p['ci_pt'][1]:+.1f}）"


def fail_kinds(rows, tag, cam, keys):
    c = collections.Counter()
    for (s, task, ep) in keys:
        x = rows.get((tag, s, cam, task, ep))
        if x is not None and not x["success"]:
            c[kind(x)] += 1
    return c


def main(sources):
    rows, errors = load(sources)
    tags = collections.defaultdict(set)
    for (t, s, c, _, _) in rows:
        tags[t].add(c)
    err_tags = {t: parse_err(t[len(BASE) + 1:]) for t in tags if t.startswith(BASE + "+")}
    err_tags = {t: e for t, e in err_tags.items() if e}
    md = ["# 第四轮结果分析：标定误差和遮住相机", "", f"来源：{', '.join(str(s) for s in sources)}", "",
          f"有效回合 {len(rows)}（含前三轮）；出错不计的记录 {sum(errors.values())}", ""]
    summary = dict(episodes=len(rows), round4_episodes=sum(1 for k in rows if k[0] in err_tags or "blind" in k[0]))

    # 翻转率参照：同相机基线重复两遍
    flip = {}
    for cam in tags.get(f"{BASE}+r2", ()):
        p = paired_ref(rows, f"{BASE}+r2", BASE, cam)
        if p:
            flip[cam] = (p["won"] + p["lost"]) / p["n"]
    summary["flip_ref"] = flip

    # 1. 标定误差曲线
    curve = {}
    shift_cams = sorted({c for t in err_tags for c in tags[t] if c != "nominal"}, key=round3.cam_order)
    md += ["## 1. 标定误差下的深度校正（偏移相机）", "",
           "“对无误差校正”是和第三轮无误差深度校正在同一回合上配对；“对基线”是和不校正配对。"
           "保留收益 = (该误差 − 基线) / (无误差校正 − 基线)。", ""]
    for cam in shift_cams:
        b = paired_ref(rows, DEPTH, BASE, cam)
        if not b:
            continue
        md += [f"### {cam}：基线 {rate(b['base'], b['n'])}，无误差校正 {rate(b['new'], b['n'])}（{b['n']} 个配对回合，净差 {fmt(b)}）", "",
               "| 误差 | 成功率 | 对无误差校正：救回 / 弄坏 | 净差（百分点，95%区间） | p | 对基线：净差 | p | 保留收益 | 翻转率 |",
               "|---|---|---|---|---|---|---|---|---|"]
        gain = b["new"] - b["base"]
        cc = dict(base=b, rows={})
        for t in sorted((t for t in err_tags if cam in tags[t]), key=lambda t: err_sort(err_tags[t])):
            vr = paired_ref(rows, t, DEPTH, cam)
            vb = paired_ref(rows, t, BASE, cam)
            if not vr or not vb:
                continue
            keep = (vb["new"] - vb["base"]) / gain if gain else float("nan")
            cc["rows"][t] = dict(err=err_tags[t], vs_depth=vr, vs_base=vb, kept=keep,
                                 flip=(vr["won"] + vr["lost"]) / vr["n"])
            md.append(f"| {err_label(err_tags[t])} | {rate(vr['new'], vr['n'])} | {vr['won']} / {vr['lost']} | {fmt(vr)} | {vr['p']:.3g} | "
                      f"{fmt(vb)} | {vb['p']:.3g} | {100 * keep:.0f}% | {100 * cc['rows'][t]['flip']:.0f}% |")
        ref = flip.get(cam)
        md += ["", f"同相机基线重复两遍的翻转率：{('%.0f%%' % (100 * ref)) if ref is not None else '（这个相机没有重复）'}。"
               "某种误差对无误差校正的翻转率接近它、净差也不显著，就说明这种误差基本没影响。", ""]
        curve[cam] = cc
    summary["curve"] = curve

    # 1b. 逐任务集
    md += ["### 逐任务集成功率（基线 / 无误差校正 / 各误差）", ""]
    for cam in curve:
        md += [f"**{cam}**", "", "| 方式 | " + " | ".join(SHORT[s] for s in SUITES) + " |", "|---|" + "---|" * len(SUITES)]
        lines = [("基线", BASE), ("无误差校正", DEPTH)] + [(err_label(err_tags[t]), t) for t in curve[cam]["rows"]]
        for name, t in lines:
            cells = []
            for s in SUITES:
                # 基线和无误差校正取它俩的配对；各误差取和无误差校正的配对
                q = paired_ref(rows, DEPTH if t == BASE else t, BASE if t in (BASE, DEPTH) else DEPTH, cam, [s])
                cells.append(rate(q["base"] if t == BASE else q["new"], q["n"]) if q else "-")
            md.append(f"| {name} | " + " | ".join(cells) + " |")
        md.append("")

    # 1c. 失败类型
    md += ["### 失败类型（同一批配对回合）", "", "| 相机 | 方式 | 失败数 | " + " | ".join(KIND_CN.values()) + " |",
           "|---|---|---|" + "---|" * len(KIND_CN)]
    fk = {}
    for cam in curve:
        keys = [(s, task, ep) for (t, s, c, task, ep) in rows if t == DEPTH and c == cam]
        for name, t in [("基线", BASE), ("无误差校正", DEPTH)] + [(err_label(err_tags[t]), t) for t in curve[cam]["rows"]]:
            c = fail_kinds(rows, t, cam, keys)
            fk[f"{t}|{cam}"] = dict(c)
            md.append(f"| {cam} | {name} | {sum(c.values())} | " + " | ".join(str(c.get(k, 0)) for k in KIND_CN) + " |")
    summary["failure_kinds"] = fk
    md.append("")

    # 2. 标准视角下给错标定
    md += ["## 2. 相机没动，却按错误的标定去校正（标准视角）", "",
           "| 误差 | 配对回合 | 基线 | 该方式 | 救回 / 弄坏 | 净差（百分点，95%区间） | p | 翻转率 / 基线重复 |",
           "|---|---|---|---|---|---|---|---|"]
    nom = {}
    for t in sorted((t for t in err_tags if "nominal" in tags[t]), key=lambda t: err_sort(err_tags[t])):
        p = paired_ref(rows, t, BASE, "nominal")
        if not p:
            continue
        nom[t] = p
        fr = (p["won"] + p["lost"]) / p["n"]
        md.append(f"| {err_label(err_tags[t])} | {p['n']} | {rate(p['base'], p['n'])} | {rate(p['new'], p['n'])} | {p['won']} / {p['lost']} | "
                  f"{fmt(p)} | {p['p']:.3g} | {100 * fr:.0f}% / {('%.0f%%' % (100 * flip['nominal'])) if 'nominal' in flip else '-'} |")
    summary["nominal_wrong_calib"] = nom
    md.append("")

    # 3. 遮住相机
    md += ["## 3. 遮住一台相机", "", "| 遮住 | 相机 | 配对回合 | 基线 | 遮住后 | 救回 / 弄坏 | 净差（百分点，95%区间） | p | "
           + " | ".join(SHORT[s] for s in SUITES) + " |", "|---|---|---|---|---|---|---|---|" + "---|" * len(SUITES)]
    blind = {}
    for t in sorted(t for t in tags if t.startswith(BASE + "+blind")):
        for cam in sorted(tags[t], key=round3.cam_order):
            p = paired_ref(rows, t, BASE, cam)
            if not p:
                continue
            per = {s: paired_ref(rows, t, BASE, cam, [s]) for s in SUITES}
            blind[f"{t}|{cam}"] = dict(all=p, suites=per)
            who = "第三人称" if t.endswith("blindA") else "手腕"
            md.append(f"| {who} | {cam} | {p['n']} | {rate(p['base'], p['n'])} | {rate(p['new'], p['n'])} | {p['won']} / {p['lost']} | "
                      f"{fmt(p)} | {p['p']:.3g} | "
                      + " | ".join(f"{rate(q['base'], q['n'])}→{rate(q['new'], q['n'])}" if q else "-" for q in per.values()) + " |")
    summary["blind"] = blind
    md.append("")
    if blind:
        md += ["失败类型（遮住后）：", ""]
        for k, v in blind.items():
            t, cam = k.split("|")
            keys = [(s, task, ep) for (t2, s, c, task, ep) in rows if t2 == t and c == cam]
            c = fail_kinds(rows, t, cam, keys)
            cb = fail_kinds(rows, BASE, cam, keys)
            md.append(f"- {t[len(BASE) + 1:]} @ {cam}：" + "，".join(f"{KIND_CN[x]} {c.get(x, 0)}（基线 {cb.get(x, 0)}）" for x in KIND_CN))
        md.append("")

    # 4. 推理等待
    ms = collections.defaultdict(list)
    for (t, _, _, _, _), r in rows.items():
        if (t in err_tags or "blind" in t) and r.get("infer_ms"):
            ms["round4"].append(r["infer_ms"])
    if ms["round4"]:
        v = sorted(ms["round4"])
        md += [f"第四轮每次请求的等待：中位数 {v[len(v) // 2]:.0f} ms（{len(v)} 个回合）", ""]
        summary["infer_ms_median"] = v[len(v) // 2]

    (HERE / "round4_report.md").write_text("\n".join(md), encoding="utf-8")
    (HERE / "round4_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
