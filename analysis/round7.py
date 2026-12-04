"""第七轮（eval_plan7）结果分析：第二个模型 OpenVLA-OFT，在同样的相机偏移下看校正画面是否同样有用。

    python -I vla_analysis/round7.py <结果包.tar.gz 或 results/eval 目录> [更多来源 ...]

OFT 的记录标签是 openvla_oft（+补救方式），π0.5 的是 pi05_libero。两个模型用同样的初始状态和
同样的深度噪声随机数（只由 (种子, 任务, 回合) 决定），所以可以按 (任务集, 相机, 任务, 回合) 配对。
输出 vla_analysis/round7_report.md 和 round7_summary.json。

1. 不校正：OFT 在训练视角和 13 个偏移相机上的成功率，对 π0.5（同一回合配对）。
2. 新搬法（rwo，无误差深度）：OFT 校正后对 OFT 不校正；合计收回多少偏移损失；和 π0.5 的收益并排。
3. 旧搬法对新搬法（OFT，5 个相机）。
4. 深度噪声：OFT 新搬法 1%、3%，旧搬法 3%。
5. 失败类型。
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from round3 import BASE, KIND_CN, rate, load  # noqa: E402
from round4 import paired_ref, fmt, fail_kinds  # noqa: E402
from round6 import CAMS, pooled, cmp  # noqa: E402

OFT = "openvla_oft"


def T(mode, model=OFT):
    return f"{model}+{mode}" if mode else model


def main(sources):
    rows, errors = load(sources)
    oft_err = {t: n for t, n in errors.items() if t.startswith(OFT)}
    n_oft = sum(1 for k in rows if k[0].startswith(OFT))
    md = ["# 第七轮结果分析：第二个模型 OpenVLA-OFT", "", f"来源：{', '.join(str(s) for s in sources)}", "",
          f"有效回合 {len(rows)}（含前六轮）；OFT 的回合 {n_oft}；OFT 出错不计的记录 {sum(oft_err.values())}"
          f"{'（' + str(oft_err) + '）' if oft_err else ''}", ""]
    summary = dict(episodes=len(rows), oft_episodes=n_oft, errors_oft=oft_err)
    RWO, DEPTH = T("depth+rwo"), T("depth")

    # 1. 不校正
    md += ["## 1. 不校正：OFT 对 π0.5（同一回合配对）", "",
           "| 相机 | 回合 | π0.5 | OFT | OFT 对 π0.5：OFT 成/π0.5 败 对 反过来，净差（95%区间），p |", "|---|---|---|---|---|"]
    s1 = {}
    for cam in ["nominal"] + CAMS:
        p = paired_ref(rows, OFT, BASE, cam)
        if not p:
            continue
        s1[cam] = p
        md.append(f"| {cam} | {p['n']} | {rate(p['base'], p['n'])} | {rate(p['new'], p['n'])} | {cmp(p)} |")
    nom = s1.get("nominal")
    allp = pooled(rows, OFT, BASE, CAMS)
    if allp:
        md.append(f"| **13 个偏移相机合计** | {allp['n']} | {rate(allp['base'], allp['n'])} | {rate(allp['new'], allp['n'])} | {cmp(allp)} |")
        s1["pooled"] = allp
    if nom and allp:
        drop_o = 100 * (nom["new"] / nom["n"] - allp["new"] / allp["n"])
        drop_p = 100 * (nom["base"] / nom["n"] - allp["base"] / allp["n"])
        md += ["", f"相机偏移造成的平均下降（训练视角减 13 个偏移相机的平均）：OFT {drop_o:.1f} 个点，π0.5 {drop_p:.1f} 个点。"]
        summary["shift_drop_pt"] = dict(oft=drop_o, pi05=drop_p)
    md.append("")
    summary["base"] = s1

    # 2. 新搬法
    md += ["## 2. 新搬法（无误差深度）：OFT 校正后对不校正，和 π0.5 并排", "",
           "| 相机 | 回合 | OFT 不校正 | OFT 新搬法 | OFT：救回/弄坏，净差（95%区间），p | π0.5 新搬法对不校正 | 校正后 OFT 对 π0.5 |",
           "|---|---|---|---|---|---|---|"]
    s2 = {}
    for cam in CAMS:
        v = paired_ref(rows, RWO, OFT, cam)
        if not v:
            continue
        vp = paired_ref(rows, T("depth+rwo", BASE), BASE, cam)
        vx = paired_ref(rows, RWO, T("depth+rwo", BASE), cam)
        s2[cam] = dict(oft=v, pi05=vp, oft_vs_pi05_corrected=vx)
        md.append(f"| {cam} | {v['n']} | {rate(v['base'], v['n'])} | {rate(v['new'], v['n'])} | {cmp(v)} | "
                  f"{fmt(vp) if vp else '-'} | {fmt(vx) if vx else '-'} |")
    po, pp = pooled(rows, RWO, OFT, CAMS), pooled(rows, T("depth+rwo", BASE), BASE, CAMS)
    px = pooled(rows, RWO, T("depth+rwo", BASE), CAMS)
    if po:
        md.append(f"| **合计** | {po['n']} | {rate(po['base'], po['n'])} | {rate(po['new'], po['n'])} | {cmp(po)} | "
                  f"{fmt(pp) if pp else '-'} | {fmt(px) if px else '-'} |")
        s2["pooled"] = dict(oft=po, pi05=pp, oft_vs_pi05_corrected=px)
        if nom:
            lost = 100 * nom["new"] / nom["n"] - 100 * po["base"] / po["n"]
            back = po["diff_pt"]
            md += ["", f"OFT 偏移损失 {lost:.1f} 个点，新搬法收回 {back:+.1f} 个点"
                       + (f"（{100 * back / lost:.0f}%）" if lost > 0 else "") + "。"]
            summary["oft_recovered"] = dict(lost_pt=lost, back_pt=back)
    md.append("")
    summary["rwo"] = s2

    # 3. 旧搬法对新搬法
    md += ["## 3. OFT：旧搬法对新搬法", "", "| 相机 | 回合 | 不校正 | 旧搬法 | 新搬法 | 新对旧 | 旧对不校正 |", "|---|---|---|---|---|---|---|"]
    s3 = {}
    for cam in CAMS:
        vo = paired_ref(rows, RWO, DEPTH, cam)
        if not vo:
            continue
        ob = paired_ref(rows, DEPTH, OFT, cam)
        vb = paired_ref(rows, RWO, OFT, cam)
        s3[cam] = dict(new_vs_old=vo, old_vs_base=ob)
        md.append(f"| {cam} | {vo['n']} | {rate(vb['base'], vb['n']) if vb else '-'} | {rate(vo['base'], vo['n'])} | "
                  f"{rate(vo['new'], vo['n'])} | {cmp(vo)} | {fmt(ob) if ob else '-'} |")
    md.append("")
    summary["old_vs_new"] = s3

    # 4. 深度噪声
    md += ["## 4. OFT：深度噪声", "", "| 相机 | 方式 | 回合 | 成功率 | 对同搬法无误差 | 对不校正 | π0.5 同样设置对同搬法无误差 |",
           "|---|---|---|---|---|---|---|"]
    s4 = {}
    for cam in ("yaw+45", "pitch+20"):
        for mode, clean, name in (("depth+dn1+rwo", "depth+rwo", "新搬法 + 噪声 1%"), ("depth+dn3+rwo", "depth+rwo", "新搬法 + 噪声 3%"),
                                  ("depth+dn3", "depth", "旧搬法 + 噪声 3%")):
            vc = paired_ref(rows, T(mode), T(clean), cam)
            if not vc:
                continue
            vb = paired_ref(rows, T(mode), OFT, cam)
            vp = paired_ref(rows, T(mode, BASE), T(clean, BASE), cam)
            s4[f"{cam}|{mode}"] = dict(vs_clean=vc, vs_base=vb, pi05_vs_clean=vp)
            md.append(f"| {cam} | {name} | {vc['n']} | {rate(vc['new'], vc['n'])} | {cmp(vc)} | {fmt(vb) if vb else '-'} | "
                      f"{fmt(vp) if vp else '-'} |")
    md.append("")
    summary["noise"] = s4

    # 5. 失败类型
    kinds = list(KIND_CN)
    md += ["## 5. OFT 失败类型（同一批回合）", "",
           "| 相机 | 方式 | 失败数 | " + " | ".join(KIND_CN[k] for k in kinds) + " |", "|---|---|---|" + "---|" * len(kinds)]
    for cam in ("nominal", "yaw+45", "yaw+60", "pitch+20"):
        keys = [(s, task, ep) for (t, s, c, task, ep) in rows if t == OFT and c == cam]
        for tag, name in ((BASE, "π0.5 不校正"), (OFT, "OFT 不校正"), (DEPTH, "OFT 旧搬法"), (RWO, "OFT 新搬法")):
            c = fail_kinds(rows, tag, cam, keys)
            if sum(c.values()):
                md.append(f"| {cam} | {name} | {sum(c.values())} | " + " | ".join(str(c.get(k, 0)) for k in kinds) + " |")
    md.append("")

    # 6. 按任务计算的区间（2026-12-01 审计后加：同一任务的回合不独立，上面按回合算的区间偏窄）
    from round8 import pairs as tpairs, stat as tstat, holm, C13
    E = set(range(5))
    big = ["yaw-45", "yaw+30", "yaw+45", "yaw+60", "pitch+20"]
    tests = [("OFT 新搬法 对 OFT 不校正（13 个相机）", tpairs(rows, RWO, OFT, C13, E)),
             ("OFT 新搬法 对 OFT 旧搬法（5 个相机）", tpairs(rows, RWO, DEPTH, big, E)),
             ("OFT 不校正 对 π0.5 不校正（13 个相机）", tpairs(rows, OFT, BASE, C13, E)),
             ("OFT 新搬法 对 π0.5 新搬法（13 个相机）", tpairs(rows, RWO, T("depth+rwo", BASE), C13, E))]
    st = [tstat(P, 70 + i) for i, (_, P) in enumerate(tests)]
    hp = holm([x["p_task"] if x else 1.0 for x in st])
    md += ["## 6. 按任务计算的区间和 p 值（以这一节为准）", "",
           "重抽样和置换的单位是任务（40 个），四个比较之间做 Holm 校正。", "",
           "| 比较 | 配对 | 参照 | 前者 | 前者成/参照败 对 反过来 | 净差（按任务的 95% 区间） | p（按任务） | Holm 后 |", "|---|---|---|---|---|---|---|---|"]
    summary["task_level"] = {}
    for (name, _), x, h in zip(tests, st, hp):
        if x:
            md.append(f"| {name} | {x['n']} | {x['ref']:.1f}% | {x['new']:.1f}% | {x['won']}/{x['lost']} | "
                      f"{x['diff']:+.1f}（{x['lo']:+.1f}～{x['hi']:+.1f}） | {x['p_task']:.3g} | {h:.3g} |")
            summary["task_level"][name] = dict(x, holm=h)
    md.append("")

    out = HERE / "round7_report.md"
    out.write_text("\n".join(md), encoding="utf-8")
    (HERE / "round7_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(md))
    print(f"\n写好：{out}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(sys.argv[1:])
