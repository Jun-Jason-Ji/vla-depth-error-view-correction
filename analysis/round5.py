"""第五轮（eval_plan5）结果分析：单目深度、更像真实的深度误差、偏移大小 × 深度噪声、像素误差能不能预测成功率。

    python -I vla_analysis/round5.py <结果包.tar.gz 或 results/eval 目录> [更多来源 ...]

结果包是累积的（含前四轮），读数据和配对统计沿用 round3.py / round4.py。
输出 vla_analysis/round5_report.md 和 round5_summary.json。

1. 单目深度（mono 不对齐 / monoA 按桌面对齐）：和基线、和无误差深度校正配对；对齐系数和深度误差。
2. 关键两格（yaw+45、pitch+20）加到 400 个回合后：基线 vs 无误差校正。
3. 更像真实的深度误差（ds 低频、dsc/dscm 整体比例）和补救（med 中值滤波、fill 补缺失）。
4. 偏移大小 × 逐像素深度噪声（dn1、dn3）：把第四轮的 yaw+45、pitch+20 也放进来连成曲线。
5. 像素误差（记录里的 warp 字段，第五轮才有）和成功率的关系：按格子算秩相关，再分“整体偏移类”和“零散类”误差。
"""
import collections
import json
import math
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import round3  # noqa: E402
from round3 import BASE, SUITES, SHORT, KIND_CN, kind, rate, load  # noqa: E402
from round4 import paired_ref, fmt, fail_kinds  # noqa: E402

DEPTH = f"{BASE}+depth"
NUM = re.compile(r"(erot|etr|dn|dh|dscm|dsc|ds)(\d+(?:p\d+)?)")
CN = {"erot": "朝向误差 {}°", "etr": "位置误差 {} cm", "dn": "逐像素噪声 {}%", "dh": "缺失 {}%", "ds": "低频误差 {}%",
      "dsc": "整体偏大 {}%", "dscm": "整体偏小 {}%"}
FLAG = {"med": "中值滤波", "fill": "补缺失", "mono": "单目深度", "monoA": "单目深度+桌面对齐"}
# “整体偏移类”误差：整幅画面一起平移、变形；“零散类”：每个像素各错各的
SMOOTH_KINDS = {"erot", "etr", "dsc", "dscm", "ds"}


def parse(tag):
    """'pi05_libero+depth+dn3+med' -> ({'dn': 3.0}, {'med'})；不是 depth 系列返回 None。"""
    if not tag.startswith(DEPTH):
        return None
    rest = tag[len(DEPTH):].lstrip("+")
    nums, flags = {}, set()
    for p in filter(None, rest.split("+")):
        m = NUM.fullmatch(p)
        if m:
            nums[m.group(1)] = float(m.group(2).replace("p", "."))
        elif p in FLAG:
            flags.add(p)
        else:
            return None
    return nums, flags


def label(tag):
    if tag == BASE:
        return "基线（不校正）"
    if tag == DEPTH:
        return "无误差深度校正"
    nums, flags = parse(tag)
    parts = [CN[k].format(f"{v:g}") for k, v in nums.items()] + [FLAG[f] for f in sorted(flags)]
    return " + ".join(parts)


def warp_stats(rows, tag, cam):
    """这一格所有回合的 warp 记录取平均：像素误差中位数、90% 分位、深度相对误差、单目对齐系数、单目耗时。"""
    acc = collections.defaultdict(list)
    for (t, s, c, task, ep), r in rows.items():
        if t == tag and c == cam and r.get("warp"):
            for k, v in r["warp"].items():
                if isinstance(v, (int, float)):
                    acc[k].append(v)
    return {k: statistics.fmean(v) for k, v in acc.items()} | ({"n": len(acc["px_med"])} if acc.get("px_med") else {})


def spearman(x, y):
    if len(x) < 3:
        return float("nan")
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    rx, ry = ranks(x), ranks(y)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else float("nan")


def fpx(w, k):
    return f"{w[k]:.1f}" if k in w else "-"


def cell_table(rows, tags, cams, md, title):
    """每个 (方式, 相机)：成功率、对无误差校正、对基线、像素误差。返回汇总。"""
    out = {}
    md += [title, "", "| 相机 | 方式 | 回合 | 成功率 | 对无误差校正：救回/弄坏，净差（95%区间） | p | 对基线：净差 | p | 像素误差 中位/90% | 深度相对误差 |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for cam in cams:
        for t in tags:
            vd = paired_ref(rows, t, DEPTH, cam)
            vb = paired_ref(rows, t, BASE, cam)
            if not vb:
                continue
            w = warp_stats(rows, t, cam)
            out[f"{t}|{cam}"] = dict(vs_depth=vd, vs_base=vb, warp=w)
            zr = f"{100 * w['zrel_med']:.1f}%" if "zrel_med" in w else "-"
            dcol = (f"{vd['won']}/{vd['lost']}，{fmt(vd)} | {vd['p']:.3g}") if vd else "- | -"
            md.append(f"| {cam} | {label(t)} | {vb['n']} | {rate(vb['new'], vb['n'])} | {dcol} | {fmt(vb)} | {vb['p']:.3g} | "
                      f"{fpx(w, 'px_med')} / {fpx(w, 'px_p90')} | {zr} |")
    md.append("")
    return out


def main(sources):
    rows, errors = load(sources)
    tags = collections.defaultdict(set)
    for (t, s, c, _, _) in rows:
        tags[t].add(c)
    depth_tags = [t for t in tags if t.startswith(DEPTH + "+") and parse(t)]
    r5 = [t for t in depth_tags if any(r.get("warp") for k, r in rows.items() if k[0] == t)]
    md = ["# 第五轮结果分析：单目深度、深度误差的形状、偏移大小", "", f"来源：{', '.join(str(s) for s in sources)}", "",
          f"有效回合 {len(rows)}（含前四轮）；出错不计的记录 {sum(errors.values())}；"
          f"带像素误差记录（第五轮）的 depth 回合 {sum(1 for r in rows.values() if r.get('warp'))}", ""]
    if any("mono" in t for t in errors):
        md += [f"**注意**：单目深度有出错的记录 { {t: n for t, n in errors.items() if 'mono' in t} }，多半是深度服务没起来。", ""]
    summary = dict(episodes=len(rows), errors=dict(errors))
    cams_all = sorted({c for t in r5 for c in tags[t]}, key=round3.cam_order)

    # 2. 关键两格（放前面：后面所有比较的参照）
    md += ["## 1. 参照：关键两格加到 400 个回合", "", "| 相机 | 回合 | 基线 | 无误差校正 | 救回/弄坏 | 净差（95%区间） | p | 0–4 号回合 | 5–9 号回合 |",
           "|---|---|---|---|---|---|---|---|---|"]
    ref = {}
    for cam in ("yaw+45", "pitch+20"):
        p = paired_ref(rows, DEPTH, BASE, cam)
        if not p:
            continue
        halves, qs = [], []
        for lo in (0, 5):
            sub = {k: v for k, v in rows.items() if lo <= k[4] < lo + 5}
            q = paired_ref(sub, DEPTH, BASE, cam)
            qs.append(q)
            halves.append(f"{rate(q['base'], q['n'])}→{rate(q['new'], q['n'])}（{q['n']}）" if q else "-")
        ref[cam] = p
        md.append(f"| {cam} | {p['n']} | {rate(p['base'], p['n'])} | {rate(p['new'], p['n'])} | {p['won']}/{p['lost']} | {fmt(p)} | "
                  f"{p['p']:.3g} | {halves[0]} | {halves[1]} |")
        if all(qs):
            # 两半净差之差的近似 z：每半的标准误取 95% 区间半宽 / 1.96
            se = (sum(((q["ci_pt"][1] - q["ci_pt"][0]) / 2 / 1.96) ** 2 for q in qs)) ** 0.5
            z = abs(qs[0]["diff_pt"] - qs[1]["diff_pt"]) / se if se else 0.0
            ref_halves = ref.setdefault("_halves_z", {})
            ref_halves[cam] = round(z, 2)
    hz = ref.pop("_halves_z", {})
    bad = [c for c, z in hz.items() if z > 1.96]
    md += ["", "0–4 号是第三轮跑的、5–9 号是第五轮新补的同一设置。"
           + (f"{'、'.join(bad)} 两半的净差差得超出偶然范围（|z|>1.96），说明两轮之间可能有别的东西变了。" if bad
              else f"两半的净差在偶然范围内一致（|z| = {', '.join(f'{c} {z}' for c, z in hz.items())}），两轮可以合并。"), ""]
    summary["reference"] = ref

    # 1. 单目深度
    mono_tags = sorted((t for t in r5 if parse(t)[1] & {"mono", "monoA"}), key=label)
    if mono_tags:
        summary["mono"] = cell_table(rows, mono_tags, sorted({c for t in mono_tags for c in tags[t]}, key=round3.cam_order),
                                     md, "## 2. 单目深度：只有彩色相机时能不能校正")
        md += ["| 相机 | 方式 | 对齐系数 a（比例） | b（米） | 单目每次耗时 | 桌面高度 / 物体中心高度 |", "|---|---|---|---|---|---|"]
        for t in mono_tags:
            for cam in sorted(tags[t], key=round3.cam_order):
                w = warp_stats(rows, t, cam)
                md.append(f"| {cam} | {label(t)} | {w.get('align_a', float('nan')):.3f} | {w.get('align_b', float('nan')):+.3f} | "
                          f"{w.get('mono_ms', float('nan')):.0f} ms | {w.get('table_z', float('nan')):.3f} / {w.get('plane_z', float('nan')):.3f} |")
        md += ["", "保留收益 = (单目 − 基线) / (无误差校正 − 基线)。无误差校正本身提升不显著的相机上，这个比例没有意义。", ""]
        for t in mono_tags:
            for cam in sorted(tags[t], key=round3.cam_order):
                vb, b = paired_ref(rows, t, BASE, cam), paired_ref(rows, DEPTH, BASE, cam)
                if vb and b and b["new"] != b["base"] and b["p"] < 0.05:
                    md.append(f"- {label(t)} @ {cam}：保留收益 {100 * vb['diff_pt'] / b['diff_pt']:.0f}%"
                              f"（无误差校正净差 {fmt(b)}）")
        md.append("")

    # 3. 更像真实的深度误差 + 补救
    real_tags = sorted((t for t in r5 if not parse(t)[1] & {"mono", "monoA"}
                        and (set(parse(t)[0]) & {"ds", "dsc", "dscm"} or parse(t)[1] & {"med", "fill"})), key=label)
    # 第四轮对应的“没补救”版本一起列，方便看补救前后
    partner = [t for t in depth_tags if t not in r5 and any(
        parse(t)[0] == parse(x)[0] and not parse(t)[1] for x in real_tags)]
    if real_tags:
        summary["realistic"] = cell_table(rows, sorted(set(real_tags) | set(partner), key=label), ["yaw+45", "pitch+20"], md,
                                          "## 3. 深度误差的形状，以及滤波、补缺失能不能救回来（不带像素误差的行是第四轮的对照）")

    # 4. 偏移大小 × 逐像素噪声
    sweep = {}
    md += ["## 4. 偏移越大，越怕逐像素深度噪声吗", "", "| 相机 | 平移距离 | 无误差校正 对基线 | 噪声 1%：对无误差校正 | 像素误差 | 噪声 3%：对无误差校正 | 像素误差 |",
           "|---|---|---|---|---|---|---|"]
    for cam in sorted({c for t in (f"{DEPTH}+dn1", f"{DEPTH}+dn3") for c in tags.get(t, ())}, key=round3.cam_order):
        b = paired_ref(rows, DEPTH, BASE, cam)
        moved = [r["camera_info"].get("moved_m") for k, r in rows.items() if k[0] == DEPTH and k[2] == cam and r.get("camera_info")]
        moved = statistics.fmean(m for m in moved if m is not None) if any(m is not None for m in moved) else float("nan")
        cells = []
        for n in ("dn1", "dn3"):
            v = paired_ref(rows, f"{DEPTH}+{n}", DEPTH, cam)
            w = warp_stats(rows, f"{DEPTH}+{n}", cam)
            cells += [f"{fmt(v)}（p={v['p']:.2g}）" if v else "-", fpx(w, "px_med")]
            sweep[f"{n}|{cam}"] = dict(vs_depth=v, warp=w, moved_m=moved)
        md.append(f"| {cam} | {100 * moved:.0f} cm | {fmt(b) if b else '-'} | " + " | ".join(cells) + " |")
    md += ["", "第四轮的 yaw+45、pitch+20 没有像素误差记录（显示为 -）。", ""]
    summary["sweep"] = sweep

    # 5. 像素误差能不能预测
    pts = []
    for t in r5:
        nums, flags = parse(t)
        if flags & {"mono", "monoA"}:
            continue
        for cam in tags[t]:
            v = paired_ref(rows, t, DEPTH, cam)
            w = warp_stats(rows, t, cam)
            if v and "px_med" in w:
                cls = "整体偏移类" if set(nums) <= SMOOTH_KINDS else "零散类"
                pts.append(dict(tag=t, cam=cam, cls=cls, px_med=w["px_med"], px_p90=w["px_p90"], diff=v["diff_pt"]))
    if pts:
        md += ["## 5. 像素误差能不能预测校正后的成功率（每格一个点：像素误差 vs 对无误差校正的净差）", "",
               "| 误差类 | 格数 | 秩相关（像素误差中位数） | 秩相关（90% 分位） |", "|---|---|---|---|"]
        for cls in ("零散类", "整体偏移类", "全部"):
            sel = [p for p in pts if cls == "全部" or p["cls"] == cls]
            md.append(f"| {cls} | {len(sel)} | {spearman([p['px_med'] for p in sel], [p['diff'] for p in sel]):+.2f} | "
                      f"{spearman([p['px_p90'] for p in sel], [p['diff'] for p in sel]):+.2f} |")
        md += ["", "秩相关接近 −1：像素误差越大、掉得越多，可以拿来决定要不要校正（第六轮）；接近 0：光看像素误差没用。", "",
               "| 相机 | 方式 | 类 | 像素误差 中位/90% | 对无误差校正净差 |", "|---|---|---|---|---|"]
        for p in sorted(pts, key=lambda p: p["px_med"]):
            md.append(f"| {p['cam']} | {label(p['tag'])} | {p['cls']} | {p['px_med']:.1f} / {p['px_p90']:.1f} | {p['diff']:+.1f} |")
        md.append("")
    summary["predictor_points"] = pts

    # 失败类型：单目深度和补救
    show = [t for t in mono_tags + real_tags]
    if show:
        md += ["## 6. 失败类型（和基线同一批回合）", "", "| 相机 | 方式 | 失败数 | " + " | ".join(KIND_CN.values()) + " |",
               "|---|---|---|" + "---|" * len(KIND_CN)]
        for cam in ("yaw+45", "pitch+20"):
            for t in [BASE, DEPTH] + show:
                if cam not in tags.get(t, ()):
                    continue
                keys = [(s, task, ep) for (t2, s, c, task, ep) in rows if t2 == (t if t != BASE else DEPTH) and c == cam]
                c = fail_kinds(rows, t, cam, keys)
                md.append(f"| {cam} | {label(t)} | {sum(c.values())} | " + " | ".join(str(c.get(k, 0)) for k in KIND_CN) + " |")
        md.append("")

    (HERE / "round5_report.md").write_text("\n".join(md), encoding="utf-8")
    (HERE / "round5_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
