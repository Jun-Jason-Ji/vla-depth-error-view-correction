"""第九轮的分析：像深度相机的误差下四种搬法的比较。假设和判定标准在 round9_plan.json，跑数据之前封存。

    python -I vla_analysis/round9.py <结果包.tar.gz 或 results/eval 目录> [更多来源 ...] [--out 目录]

区间和 p 值按任务计算（round8.py 里的 stat），四个假设之间做 Holm 校正。
输出默认写到 vla_analysis/round9_report.md、round9_summary.json；试运行（假数据）必须用 --out 指到别的目录。
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from round3 import load  # noqa: E402
from round8 import stat, holm  # noqa: E402

PLAN = json.loads((HERE / "round9_plan.json").read_text(encoding="utf-8"))
CAMS, LEVELS, M = PLAN["cameras"], PLAN["noise_levels"], PLAN["methods"]
EPS = set(range(PLAN["episodes"][0], PLAN["episodes"][1] + 1))
NAME = {"old": "旧搬法", "fzr": "前向搬 + 飞点剔除 + 参考图", "rwo": "新搬法", "rwo_ref": "新搬法 + 参考图", "base": "不校正"}


def tag(model, meth, level):
    """meth 是 M 的键或 'base'；level 是 'sn2' 之类或 None。"""
    if meth == "base":
        return model
    parts = M[meth].split("+")
    return "+".join([model, parts[0]] + ([level] if level else []) + parts[1:])


def pairs(rows, model, a, b, cams, levels):
    """方式 a 对方式 b，在给定相机和误差强度上配对；base 没有误差强度之分。"""
    out = []
    for lv in levels:
        ta, tb = tag(model, a, lv), tag(model, b, lv)
        for (t, s, c, task, ep), r in rows.items():
            if t != ta or c not in cams or ep not in EPS:
                continue
            ref = rows.get((tb, s, c, task, ep))
            if ref is not None:
                out.append(((s, task), int(bool(r["success"])), int(bool(ref["success"]))))
    return out


def fmt(s):
    return (f"{s['n']} | {s['ref']:.1f}% | {s['new']:.1f}% | {s['won']}/{s['lost']} | "
            f"{s['diff']:+.1f}（{s['lo']:+.1f}～{s['hi']:+.1f}） | {s['p_task']:.3g}")


def main(sources, out_dir):
    rows, errors = load(sources)
    md = ["# 第九轮结果分析：像深度相机的误差下，四种搬法的比较", "", f"来源：{', '.join(str(s) for s in sources)}", "",
          f"封存的计划：round9_plan.json（{PLAN['sealed_at']}）。区间和 p 值都按任务计算。", ""]
    summary = {}
    need = 0.95 * len(CAMS) * len(LEVELS) * 40 * len(EPS)
    for model in PLAN["models"]:
        if not any(k[0] == tag(model, "rwo", LEVELS[0]) for k in rows):
            md += [f"## {model}：还没有第九轮的记录", ""]
            continue
        H = [("H1", "rwo", "old"), ("H2", "rwo", "fzr"), ("H3", "rwo_ref", "rwo"), ("H4", "rwo", "base")]
        S = [stat(pairs(rows, model, a, b, CAMS, LEVELS), i + 1) for i, (_, a, b) in enumerate(H)]
        hp = holm([s["p_task"] if s else 1.0 for s in S])
        md += [f"## {model}", "", "### 预先指定的比较（2 个相机 × 2 个误差强度合计）", "",
               "| 假设 | 前者 对 后者 | 配对 | 后者 | 前者 | 前者成/后者败 对 反过来 | 净差（按任务的 95% 区间） | p（按任务） | Holm 后 | 判定 |",
               "|---|---|---|---|---|---|---|---|---|---|"]
        res = {}
        for (h, a, b), s, q in zip(H, S, hp):
            if s is None:
                md.append(f"| {h} | {NAME[a]} 对 {NAME[b]} | 0 | - | - | - | - | - | - | 没有数据 |")
                continue
            if s["n"] < need:
                verdict = "配对不满 95%，不出判定"
            elif q < PLAN["alpha"]:
                verdict = f"有差别：{NAME[a] if s['diff'] > 0 else NAME[b]}更好"
            else:
                verdict = "没有检出差别"
            md.append(f"| {h} | {NAME[a]} 对 {NAME[b]} | {fmt(s)} | {q:.3g} | {verdict} |")
            res[h] = dict(s, holm=q, verdict=verdict)
        md += ["", "### 各格的成功率（只作描述）", "", "| 相机 | 深度误差 | 不校正 | " + " | ".join(NAME[m] for m in M) + " |",
               "|---|---|---|" + "---|" * len(M)]
        for cam in CAMS:
            for lv in [None] + LEVELS:
                cells = []
                for meth in ["base"] + list(M):
                    v = [bool(r["success"]) for (t, s, c, task, ep), r in rows.items()
                         if t == tag(model, meth, lv) and c == cam and ep in EPS]
                    cells.append(f"{100 * sum(v) / len(v):.1f}%（{len(v)}）" if v else "-")
                md.append(f"| {cam} | {lv or '无'} | " + " | ".join(cells) + " |")
        md += ["", "### 无误差时（只作描述，按任务的区间）", "", "| 前者 对 后者 | 配对 | 后者 | 前者 | 前者成/后者败 对 反过来 | 净差 | p（按任务） |", "|---|---|---|---|---|---|---|"]
        for i, (a, b) in enumerate([("rwo", "old"), ("rwo", "fzr"), ("rwo_ref", "rwo"), ("fzr", "old")]):
            s = stat(pairs(rows, model, a, b, CAMS, [None]), 20 + i)
            if s:
                md.append(f"| {NAME[a]} 对 {NAME[b]} | {fmt(s)} |")
        md.append("")
        summary[model] = res
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "round9_report.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    (out_dir / "round9_summary.json").write_text(json.dumps(dict(errors=dict(errors), results=summary), ensure_ascii=False, indent=1),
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
