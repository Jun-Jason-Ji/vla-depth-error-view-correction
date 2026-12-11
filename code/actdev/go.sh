#!/usr/bin/env bash
# 动作偏差测量（2026-12-09）。包解在 /data3/jason（ur5_vla_v100_r7 和 ur5_vla_v100_pi05 旁边）：
#   cd /data3/jason && tar -xf ur5_vla_actdev_20261209.tar && bash ur5_vla_actdev/go.sh
# 做的事：转到后台 -> 我们自己的评测还在跑就排队等它结束 -> 先跑 OpenVLA-OFT 部分，再跑 π0.5 部分 -> 打一个结果包。
# 不产生新的成功率，不改旁边两个包的记录。中断后重跑同一条命令：已有记录的回合不重做。
#   进度：cat ur5_vla_actdev/STATUS.json ur5_vla_actdev/work_*/STATUS.json
#   AD_PARTS="oft pi05"   只跑其中一部分时改这个
set -uo pipefail
AD="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${AD_ROOT:-$(cd "$AD/.." && pwd)}"
( cd "$AD" && sha256sum -c --quiet SHA256SUMS ) || { echo "[ad] 包里的文件和清单对不上，包没有传完整，请重传"; exit 2; }
PARTS="${AD_PARTS:-oft pi05}"
for part in $PARTS; do
  case "$part" in oft) P="$ROOT/ur5_vla_v100_r7" ;; pi05) P="$ROOT/ur5_vla_v100_pi05" ;; *) echo "[ad] 看不懂的部分：$part"; exit 2 ;; esac
  for f in env.sh libero_eval_n.py sim_py.sh; do
    [ -f "$P/v100/$f" ] || { echo "[ad] 缺 $P/v100/$f：这个包要解在已经跑过第十二轮的两个评测包旁边。当前目录：$ROOT"; exit 2; }
  done
done
mkdir -p "$AD/logs"
if [ -z "${AD_BG:-}" ]; then
  LOG="$AD/logs/go_$(date +%Y%m%d_%H%M%S).log"
  AD_BG=1 nohup setsid bash "${BASH_SOURCE[0]}" > "$LOG" 2>&1 < /dev/null &
  echo "[ad] 已在后台启动（部分：$PARTS）。"
  echo "[ad] 日志：tail -n 20 $LOG"
  echo "[ad] 进度：cat $AD/STATUS.json $AD/work_*/STATUS.json"
  exit 0
fi
say() { echo "[ad $(date '+%F %T')] $*"; }
st() { printf '{"state": "%s", "detail": "%s", "updated_at": "%s"}\n' "$1" "$2" "$(date '+%F %T')" > "$AD/STATUS.json.tmp" && mv "$AD/STATUS.json.tmp" "$AD/STATUS.json"; }
# 旧的 OFT 包 env.sh 只放行 5、6 号卡；3–6 号卡 12-08 起都能用（和 r12_go.sh 同样的改法）
E="$ROOT/ur5_vla_v100_r7/v100/env.sh"
if [ -f "$E" ] && grep -q '\[!56\]' "$E"; then sed -i 's/\[!56\]/[!3456]/; s/只能用 5 号和 6 号卡/只能用 3、4、5、6 号卡/' "$E"; fi
# 排队：只等我们自己的评测（旁边两个包的入口脚本和并发池），别人的任务不管
BUSY='ur5_vla_v100_(r7|pi05)/v100/(v100_run[_a-z]*\.sh|pi05_run\.sh|pool[_a-z]*\.py)'
first=1
while pgrep -f "$BUSY" > /dev/null 2>&1; do
  if [ "$first" = 1 ]; then say "我们自己的评测还在跑，排队等它结束"; first=0; fi
  st QUEUED "排队中，等我们自己的评测结束"
  sleep 60
done
rc=0
for part in $PARTS; do
  st RUNNING "正在跑 $part 部分（细节看 work_$part/STATUS.json）"
  say "启动 $part 部分"
  bash "$AD/run_part.sh" "$part" || { rc=1; say "$part 部分没有全部完成"; }
done
st PACKING "打包结果"
cd "$AD"
STAMP="$(date +%Y%m%d_%H%M%S)"; OUT="$AD/ur5_vla_results_actdev_${STAMP}.tar.gz"
items=(); for d in work_oft work_pi05; do [ -d "$d" ] && items+=("$d/logs" "$d/results" "$d/STATUS.json"); done
tar -czf "$OUT.part" --ignore-failed-read "${items[@]}" logs 2>/dev/null; mv "$OUT.part" "$OUT"
sha256sum "$(basename "$OUT")" > "$OUT.sha256"
if [ "$rc" = 0 ]; then st COMPLETE "全部完成，结果包 $(basename "$OUT")"; else st DONE_WITH_FAILURES "有没做完的部分；重跑同一条命令只补没做完的。结果包 $(basename "$OUT")"; fi
say "结束（退出码 $rc）。把 $OUT 和它的 .sha256 发回。"
exit $rc
