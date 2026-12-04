"""第三轮（eval_plan3）结果分析：重复基线的波动、大偏移下的深度校正、门控只记录的判据搜索。

    python vla_analysis/round3.py <结果包.tar.gz 或 results/eval 目录> [更早的结果包或目录 ...]

多个来源会合并，同一回合以后给的为准，键是 (标签, 任务集, 相机, 任务, 回合)；只有没出错的记录算数。
输出：vla_analysis/round3_report.md（给人看）和 round3_summary.json（给视频和后续脚本用）。

1. 重复基线：同一相机、同一回合，基线跑两遍（第二遍标签带 +r2）。两遍结果不一致的回合比例
   就是“什么都不改”时配对比较里的噪声，后面所有“救回 / 弄坏”的数字都要和它比。
2. 每种方式和基线的配对比较：救回、弄坏、净差及 95% 区间、McNemar 精确检验；
   大偏移下深度校正前后的失败类型对比。
3. gateobs（门控只记录不干预）：每次合爪按记录的两指受力和指间开度，离线重放各种判据，
   看有没有一种判据在成功的回合里几乎不报警、在失败的回合里又能报出来。
"""
import collections
import json
import math
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = "pi05_libero"
SUITES = ["libero_spatial", "libero_object", "libero_goal", "libero_10"]
SHORT = {"libero_spatial": "spatial", "libero_object": "object", "libero_goal": "goal", "libero_10": "10"}


# ---------------------------------------------------------------- 读数据
def eval_files(src):
    src = Path(src)
    if src.is_dir():
        return sorted(src.rglob("*.jsonl"))
    tmp = Path(tempfile.mkdtemp(prefix="round3_"))
    with tarfile.open(src) as t:
        members = [m for m in t.getmembers() if m.isfile() and m.name.endswith(".jsonl")
                   and "results/eval/" in m.name and ".." not in m.name and not m.name.startswith("/")]
        t.extractall(tmp, members=members, filter="data")
    return sorted(tmp.rglob("*.jsonl"))


def load(sources):
    rows, errors = {}, collections.Counter()
    for src in sources:
        for f in eval_files(src):
            for line in open(f, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("error") is not None:
                    errors[r.get("tag", "")] += 1
                    continue
                rows[(r.get("tag", ""), r["suite"], r["camera"], r["task_id"], r["episode"])] = r
    return rows, errors


def kind(r):
    d = r.get("diag")
    if not d:
        return "unknown"
    for k, name in (("dropped", "drop"), ("lifted", "lifted_not_done"), ("pinched", "pinched_not_lifted"),
                    ("touched", "touched_only")):
        if d[k]:
            return name
    return "no_contact"


KIND_CN = {"lifted_not_done": "抓起没放对", "drop": "掉落", "pinched_not_lifted": "夹住没抬起",
           "touched_only": "只碰到", "no_contact": "没碰到", "unknown": "无记录"}


# ---------------------------------------------------------------- 统计
def mcnemar_p(won, lost):
    n = won + lost
    if n == 0:
        return 1.0
    k = min(won, lost)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def paired(rows, tag, cam, suites=SUITES):
    """tag 和基线在同一相机、同一回合上的配对结果。"""
    c = collections.Counter()
    for (t, s, c2, task, ep), r in rows.items():
        if t != tag or c2 != cam or s not in suites:
            continue
        b = rows.get((BASE, s, cam, task, ep))
        if b is None:
            continue
        c["n"] += 1
        c["base"] += b["success"]
        c["new"] += r["success"]
        if b["success"] != r["success"]:
            c["won" if r["success"] else "lost"] += 1
    n, w, l = c["n"], c["won"], c["lost"]
    if n:
        d = (w - l) / n
        se = math.sqrt(max(w + l - (w - l) ** 2 / n, 0)) / n
        out = dict(n=n, base=c["base"], new=c["new"], won=w, lost=l, diff_pt=100 * d,
                   ci_pt=[100 * (d - 1.96 * se), 100 * (d + 1.96 * se)], p=mcnemar_p(w, l))
        return out
    return None


def rate(s, n):
    return f"{100 * s / n:.1f}%" if n else "-"


def tags_and_cams(rows):
    out = collections.defaultdict(set)
    for (t, s, c, _, _) in rows:
        out[t].add(c)
    return out


def cam_order(c):
    if c == "nominal":
        return (0, 0, c)
    import re
    m = re.fullmatch(r"(yaw|pitch|dolly|right|up)([+-][\d.]+)", c)
    if not m:
        return (9, 0, c)
    return (1 + ["yaw", "pitch", "dolly", "right", "up"].index(m.group(1)), abs(float(m.group(2))), c)


# ---------------------------------------------------------------- 门控记录
SETTLES = (5, 10, 15)


def close_segments(r):
    """一个 gateobs 回合里每次合爪的一段：开始、结束、每一步的 [指令, 左力, 右力, 开度]，以及这段里有没有抬起 / 掉落。"""
    tr = (r.get("gate") or {}).get("trace") or []
    d = r.get("diag") or {}
    lifted = list((d.get("lifted") or {}).values())
    dropped = list((d.get("dropped") or {}).values())
    segs, cur = [], None
    for t, cmd, fl, fr, op in tr:
        if cmd > 0:
            if cur is None:
                cur = dict(start=t, steps=[])
            cur["steps"].append((fl, fr, op))
            cur["end"] = t
        elif cur is not None:
            segs.append(cur)
            cur = None
    if cur is not None:
        segs.append(cur)
    for s in segs:
        s["lifted"] = any(s["start"] <= x <= s["end"] + 1 for x in lifted)
        s["dropped"] = any(s["start"] <= x <= s["end"] + 1 for x in dropped)
    return segs


def feat(seg, k):
    """合爪后第 k 步的两指最小力、最大力、开度；这一段不够 k 步就返回 None。"""
    if len(seg["steps"]) < k:
        return None
    fl, fr, op = seg["steps"][k - 1]
    return min(fl, fr), max(fl, fr), op


def auc(pos, neg):
    """pos 应当比 neg 小（空抓的力小、开度小）时的 AUC：随机取一对，空抓值更小的概率。"""
    if not pos or not neg:
        return float("nan")
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg])
    # 秩和法，并列取平均秩
    ranks, i = {}, 0
    vals = [v for v, _ in allv]
    while i < len(vals):
        j = i
        while j < len(vals) and vals[j] == vals[i]:
            j += 1
        ranks[vals[i]] = (i + j + 1) / 2
        i = j
    rs = sum(ranks[v] for v in pos)
    return 1 - (rs - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def make_rules(openings):
    q = sorted(openings)
    pick = lambda p: q[min(len(q) - 1, int(p * len(q)))] if q else 0.0
    rules = []
    for k in SETTLES:
        for f in (0.1, 0.5, 1, 2, 5):
            rules.append((f"第{k}步 两指最小力≤{f}N", k, lambda x, f=f: x[0] <= f))
            rules.append((f"第{k}步 两指最大力≤{f}N", k, lambda x, f=f: x[1] <= f))
        for p in (0.01, 0.05, 0.1):
            o = pick(p)
            rules.append((f"第{k}步 开度≤{o:.4f}（夹住时的{int(100 * p)}%分位）", k, lambda x, o=o: x[2] <= o))
            rules.append((f"第{k}步 开度≤{o:.4f} 且最小力≤0.5N", k, lambda x, o=o: x[2] <= o and x[0] <= 0.5))
    return rules


def gate_analysis(rows):
    eps = [(key, r) for key, r in rows.items() if key[0] == f"{BASE}+gateobs" and (r.get("gate") or {}).get("trace")]
    if not eps:
        return None
    segs = []
    for key, r in eps:
        for s in close_segments(r):
            s.update(key=key, success=r["success"], task=r["task"], kind=None if r["success"] else kind(r))
            segs.append(s)
    out = dict(episodes=len(eps), success=sum(r["success"] for _, r in eps), closes=len(segs),
               productive=sum(s["lifted"] for s in segs))
    feats = {}
    for k in SETTLES:
        good = [feat(s, k) for s in segs if s["lifted"] and feat(s, k)]
        bad = [feat(s, k) for s in segs if not s["lifted"] and feat(s, k)]
        feats[k] = dict(n_good=len(good), n_bad=len(bad),
                        auc_minF=auc([x[0] for x in bad], [x[0] for x in good]),
                        auc_maxF=auc([x[1] for x in bad], [x[1] for x in good]),
                        auc_open=auc([x[2] for x in bad], [x[2] for x in good]),
                        open_q_good=quantiles([x[2] for x in good]), open_q_bad=quantiles([x[2] for x in bad]),
                        minF_q_good=quantiles([x[0] for x in good]), minF_q_bad=quantiles([x[0] for x in bad]))
    out["features"] = feats
    openings = [feat(s, 10)[2] for s in segs if s["lifted"] and feat(s, 10)]
    rules = make_rules(openings)
    out["rules"] = replay(rows, eps, segs, rules)
    # 本来就要合着夹爪推、拧的任务：成功回合里一半以上有“合了 10 步以上却没抬起”的合爪
    per_task = collections.defaultdict(lambda: [0, 0])
    for key, r in eps:
        if r["success"]:
            per_task[r["task"]][0] += 1
            per_task[r["task"]][1] += any(s["key"] == key and not s["lifted"] and len(s["steps"]) >= 10 for s in segs)
    nongrasp = sorted(t for t, (n, k) in per_task.items() if n and k / n >= 0.5)
    out["nongrasp_tasks"] = nongrasp
    keep = [(key, r) for key, r in eps if r["task"] not in nongrasp]
    out["rules_grasp_only"] = replay(rows, keep, [s for s in segs if s["task"] not in nongrasp], rules) if keep else []
    # 合爪时没有抬起的那些段，来自哪些任务（看“本来就不是抓东西”的任务占多少）
    out["unproductive_tasks"] = collections.Counter(s["task"] for s in segs if not s["lifted"]).most_common(6)
    # 门控自己记下的“本来会干预”的事件（规则 = 第 10 步两指都 >0.5N；掉落 = 连续 3 步没力）
    ev = collections.Counter()
    ep_ev = [0, 0]
    for key, r in eps:
        e = r["gate"].get("events") or []
        for _, why in e:
            ev[why] += 1
        if e:
            ep_ev[0 if r["success"] else 1] += 1
    out["builtin"] = dict(events=dict(ev), succ_eps_with_event=ep_ev[0], fail_eps_with_event=ep_ev[1])
    return out


def replay(rows, eps, segs, rules):
    results = []
    by_ep = collections.defaultdict(list)
    for s in segs:
        by_ep[s["key"]].append(s)
    n_succ = sum(r["success"] for _, r in eps)
    n_fail = len(eps) - n_succ
    for name, k, fn in rules:
        fa_seg = sum(1 for s in segs if s["lifted"] and feat(s, k) and fn(feat(s, k)))
        det_seg = sum(1 for s in segs if not s["lifted"] and feat(s, k) and fn(feat(s, k)))
        n_good = sum(1 for s in segs if s["lifted"] and feat(s, k))
        n_bad = sum(1 for s in segs if not s["lifted"] and feat(s, k))
        alarm_ep = {key for key, ss in by_ep.items() if any(feat(s, k) and fn(feat(s, k)) for s in ss)}
        succ_alarm = sum(1 for key, r in eps if r["success"] and key in alarm_ep)
        fail_alarm = sum(1 for key, r in eps if not r["success"] and key in alarm_ep)
        fa_tasks = collections.Counter(rows[key]["task"] for key in alarm_ep if rows[key]["success"])
        results.append(dict(rule=name, settle=k, close_false_alarm=fa_seg / max(n_good, 1),
                            close_detect=det_seg / max(n_bad, 1), ep_false_alarm=succ_alarm / max(n_succ, 1),
                            ep_detect=fail_alarm / max(n_fail, 1), succ_alarm=succ_alarm, fail_alarm=fail_alarm,
                            fa_tasks=fa_tasks.most_common(3)))
    results.sort(key=lambda x: (x["ep_false_alarm"] > 0.02, -x["ep_detect"], x["ep_false_alarm"]))
    return results


def quantiles(v):
    if not v:
        return []
    v = sorted(v)
    return [round(v[min(len(v) - 1, int(p * len(v)))], 4) for p in (0.05, 0.25, 0.5, 0.75, 0.95)]


# ---------------------------------------------------------------- 报告
def main(sources):
    rows, errors = load(sources)
    tc = tags_and_cams(rows)
    md = ["# 第三轮结果分析", "", f"来源：{', '.join(str(s) for s in sources)}", "",
          f"有效回合 {len(rows)}；出错不计的记录 {sum(errors.values())}（{dict(errors)}）", ""]
    summary = dict(episodes=len(rows), errors=dict(errors))

    # 1. 重复基线
    md += ["## 1. 重复基线：什么都不改，同一回合跑两遍", "",
           "| 相机 | 配对回合 | 第一遍 | 第二遍 | 只有第二遍成功 | 只有第一遍成功 | 不一致比例 | 净差（百分点，95%区间） |",
           "|---|---|---|---|---|---|---|---|"]
    rep = {}
    for cam in sorted(tc.get(f"{BASE}+r2", ()), key=cam_order):
        p = paired(rows, f"{BASE}+r2", cam)
        if not p:
            continue
        rep[cam] = p
        md.append(f"| {cam} | {p['n']} | {rate(p['base'], p['n'])} | {rate(p['new'], p['n'])} | {p['won']} | {p['lost']} | "
                  f"{100 * (p['won'] + p['lost']) / p['n']:.1f}% | {p['diff_pt']:+.1f}（{p['ci_pt'][0]:+.1f}～{p['ci_pt'][1]:+.1f}） |")
    flips = sum(p["won"] + p["lost"] for p in rep.values())
    n_rep = sum(p["n"] for p in rep.values())
    if n_rep:
        md += ["", f"合计 {n_rep} 个配对回合里，两遍结果不一致的有 {flips} 个（{100 * flips / n_rep:.1f}%）。"
               "这就是“什么都不改”时的翻转率：某种方法在 n 个回合上救回 + 弄坏的总数，"
               f"如果和 n × {flips / n_rep:.3f} 差不多，说明它基本只是在重新抽签。", ""]
        for cam, p in rep.items():
            if cam != "nominal":
                continue
            for s in SUITES:
                q = paired(rows, f"{BASE}+r2", cam, [s])
                if q:
                    md.append(f"- 标准视角 {SHORT[s]}：第一遍 {rate(q['base'], q['n'])}，第二遍 {rate(q['new'], q['n'])}（各 {q['n']} 回合）")
        md.append("")
    summary["repeat"] = dict(by_camera=rep, flips=flips, n=n_rep)
    flip_rate = {cam: (p["won"] + p["lost"]) / p["n"] for cam, p in rep.items()}

    # 2. 各方式和基线配对
    md += ["## 2. 各种方式和基线的配对比较", "",
           "“同相机重复的翻转率”是第 1 节同一相机下两遍基线不一致的比例；方式的（救回+弄坏）/ 回合数明显高于它，"
           "才说明这个方式真的改变了模型的行为。", "",
           "| 方式 | 相机 | 配对回合 | 基线 | 该方式 | 救回 | 弄坏 | 净差（百分点，95%区间） | McNemar p | 翻转率 / 同相机重复 |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    comp = {}
    for tag in sorted(t for t in tc if t.startswith(BASE + "+") and t != f"{BASE}+r2"):
        mode = tag[len(BASE) + 1:]
        for cam in sorted(tc[tag], key=cam_order):
            p = paired(rows, tag, cam)
            if not p:
                continue
            comp[f"{mode}|{cam}"] = p
            fr = (p["won"] + p["lost"]) / p["n"]
            ref = flip_rate.get(cam)
            md.append(f"| {mode} | {cam} | {p['n']} | {rate(p['base'], p['n'])} | {rate(p['new'], p['n'])} | {p['won']} | {p['lost']} | "
                      f"{p['diff_pt']:+.1f}（{p['ci_pt'][0]:+.1f}～{p['ci_pt'][1]:+.1f}） | {p['p']:.3g} | "
                      f"{100 * fr:.0f}% / {('%.0f%%' % (100 * ref)) if ref is not None else '-'} |")
    summary["paired"] = comp
    md.append("")

    # 2b. 深度校正：按相机汇总、按任务集拆开，和失败类型
    depth_cams = sorted(tc.get(f"{BASE}+depth", ()), key=cam_order)
    if depth_cams:
        md += ["### 深度校正逐任务集", "", "| 相机 | " + " | ".join(f"{SHORT[s]} 基线→校正" for s in SUITES) + " |",
               "|---|" + "---|" * len(SUITES)]
        for cam in depth_cams:
            cells = []
            for s in SUITES:
                q = paired(rows, f"{BASE}+depth", cam, [s])
                cells.append(f"{rate(q['base'], q['n'])}→{rate(q['new'], q['n'])}（{q['n']}）" if q else "-")
            md.append(f"| {cam} | " + " | ".join(cells) + " |")
        md += ["", "### 失败类型：基线 vs 深度校正（只算配对上的回合）", "",
               "| 相机 | 方式 | 失败数 | " + " | ".join(KIND_CN[k] for k in KIND_CN) + " |",
               "|---|---|---|" + "---|" * len(KIND_CN)]
        fk = {}
        for cam in depth_cams:
            for tag in (BASE, f"{BASE}+depth"):
                c = collections.Counter()
                for (t, s, c2, task, ep), r in rows.items():
                    if t == f"{BASE}+depth" and c2 == cam:
                        x = rows.get((tag, s, cam, task, ep))
                        if x is not None and not x["success"]:
                            c[kind(x)] += 1
                fk[f"{tag}|{cam}"] = dict(c)
                md.append(f"| {cam} | {'深度校正' if '+' in tag else '基线'} | {sum(c.values())} | "
                          + " | ".join(str(c.get(k, 0)) for k in KIND_CN) + " |")
        summary["depth_failure_kinds"] = fk
        md.append("")

    # 3. 门控只记录
    g = gate_analysis(rows)
    summary["gateobs"] = g
    if g:
        md += ["## 3. 门控只记录不干预：有没有不误报的判据", "",
               f"{g['episodes']} 个回合（成功 {g['success']}），合爪 {g['closes']} 次，其中这次合爪期间有物体被抬起的 {g['productive']} 次。",
               "下面把“这次合爪抬起了物体”当作夹住了，“没抬起”当作空抓或不是在抓东西。", "",
               "| 合爪后第几步 | 抬起 / 没抬起 | AUC 最小力 | AUC 最大力 | AUC 开度 | 开度分位（抬起） | 开度分位（没抬起） | 最小力分位（抬起） | 最小力分位（没抬起） |",
               "|---|---|---|---|---|---|---|---|---|"]
        for k, f in g["features"].items():
            md.append(f"| {k} | {f['n_good']} / {f['n_bad']} | {f['auc_minF']:.2f} | {f['auc_maxF']:.2f} | {f['auc_open']:.2f} | "
                      f"{f['open_q_good']} | {f['open_q_bad']} | {f['minF_q_good']} | {f['minF_q_bad']} |")
        md += ["", "AUC = 随机取一次没抬起和一次抬起的合爪，没抬起的那次数值更小的概率；1 表示完全分得开，0.5 表示没用。", "",
               "离线重放各种判据（只要回合里有一次合爪触发就算这回合报警）。排在前面的是成功回合误报 ≤2% 里、失败回合报出最多的：", "",
               "| 判据 | 合爪误报 | 合爪检出 | 成功回合误报 | 失败回合报警 | 误报最多的任务 |", "|---|---|---|---|---|---|"]
        for x in g["rules"][:15]:
            md.append(f"| {x['rule']} | {100 * x['close_false_alarm']:.1f}% | {100 * x['close_detect']:.1f}% | "
                      f"{100 * x['ep_false_alarm']:.1f}%（{x['succ_alarm']}） | {100 * x['ep_detect']:.1f}%（{x['fail_alarm']}） | "
                      f"{'; '.join(f'{t[:40]}×{n}' for t, n in x['fa_tasks'])} |")
        ng = g["nongrasp_tasks"]
        md += ["", f"成功回合里一半以上有“合着夹爪却没抬起东西”的任务（推、拧之类，判据天然会误报）：{len(ng)} 个"
               + ("：" + "；".join(ng) if ng else ""), "",
               "排除这些任务以后再重放。注意：要排除哪些任务和判据都是从同一批回合里挑的，结果偏乐观，只能当作上限：", "",
               "| 判据 | 合爪误报 | 合爪检出 | 成功回合误报 | 失败回合报警 |", "|---|---|---|---|---|"]
        for x in g["rules_grasp_only"][:8]:
            md.append(f"| {x['rule']} | {100 * x['close_false_alarm']:.1f}% | {100 * x['close_detect']:.1f}% | "
                      f"{100 * x['ep_false_alarm']:.1f}%（{x['succ_alarm']}） | {100 * x['ep_detect']:.1f}%（{x['fail_alarm']}） |")
        ok = [x for x in g["rules"] if x["ep_false_alarm"] <= 0.02 and x["ep_detect"] >= 0.3]
        ok2 = [x for x in g["rules_grasp_only"] if x["ep_false_alarm"] <= 0.02 and x["ep_detect"] >= 0.3]
        b = g["builtin"]
        md += ["", f"原来的门控规则（第 10 步两指都 >0.5N、掉落连续 3 步）在这些回合里本会报警：{b['events']}；"
               f"有报警的成功回合 {b['succ_eps_with_event']} 个，失败回合 {b['fail_eps_with_event']} 个。", "",
               "没抬起物体的合爪最多来自：" + "；".join(f"{t}（{n}）" for t, n in g["unproductive_tasks"]), "",
               "**结论（自动判断）**：" + (f"有 {len(ok)} 条判据做到成功回合误报 ≤2% 且失败回合报警 ≥30%，最好的是“{ok[0]['rule']}”。"
                                       "报警了也不等于救得回来，要用它真的干预一轮才知道。" if ok else
                                       "全部任务一起看，没有判据能做到成功回合误报 ≤2% 同时失败回合报警 ≥30%。")
               + (f"只看需要抓起东西的任务，“{ok2[0]['rule']}”能做到（失败回合报警 {100 * ok2[0]['ep_detect']:.0f}%），"
                  "所以门控要用就必须知道当前这一步是不是在抓东西。" if ok2 else
                  "只看需要抓起东西的任务也做不到。门控按计划正式放弃，作为反面结果写进论文。"), ""]

    # 4. 速度
    sec = collections.defaultdict(list)
    for (t, s, c, _, _), r in rows.items():
        if r.get("infer_ms"):
            sec[t].append(r["infer_ms"])
    md += ["## 4. 推理等待（每次请求的平均等待，毫秒，按标签）", ""]
    for t in sorted(sec):
        v = sorted(sec[t])
        md.append(f"- {t}：中位数 {v[len(v) // 2]:.0f}，回合数 {len(v)}")
    md.append("")

    (HERE / "round3_report.md").write_text("\n".join(md), encoding="utf-8")
    (HERE / "round3_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
