#!/usr/bin/env bash
# 第十二轮 π0.5 部分在 V100 上的入口（A100 用不了时的备用路线）：
#   确认环境 -> 每张够显存的卡起一个批量推理服务 serve_batch.py -> pool_n.py 并发评测 -> 汇总、打包
# 中断后重跑同一条命令：已有记录的回合不重做。记录、日志都在这个包自己的目录里，和 OFT 的互不干扰。
#   V100_JOBS=0        同时跑的仿真进程数，0 = CPU 线程数减 8
#   V100_PLAN=…        评测计划，默认 eval_plan12.txt（和 A100 上的是同一个文件）
#   V100_NEED_MIB=16000  每张卡要的显存；启动前只看一次，够就用这张卡，不够这张卡就不用
#   PI05_MAX_BATCH=16  每个服务一次最多攒多少个请求
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
cd "$A100_WORK"
exec 8>"$A100_WORK/.pi05_run.lock"
flock -n 8 || { echo "[pi05] 另一个 pi05_run.sh 已在运行，本次不重复启动。"; exit 0; }
LOG="$A100_WORK/logs/pi05_run_$(date +%Y%m%d_%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1
say() { echo "[pi05 $(date '+%F %T')] $*"; }
PLAN="${V100_PLAN:-$HERE/eval_plan12.txt}"
NEED="${V100_NEED_MIB:-16000}"
TAG="${V100_TAG:-pi05_libero}"
PORT0="${V100_PORT:-8865}"                 # 和 OFT 的 8765 起错开
MAXB="${PI05_MAX_BATCH:-16}"
pack() { "$PI05ENV/bin/python" "$HERE/aggregate.py" "$EVAL_DIR" "$A100_WORK/results/eval_summary.json" 2>/dev/null || true
         bash "$HERE/pi05_pack.sh" || true; }
fail() { set_status "$1" "$2"; say "$2"; pack; exit 1; }

# ---- 1. 环境 ----
if [ ! -f .stamps/modeltest_ok ]; then
  bash "$HERE/pi05_setup.sh" 8>&- || fail FAILED_SETUP "环境没有装好，见上面的输出"
  [ -f .stamps/modeltest_ok ] || fail WAITING_GPU "环境装好了，但真模型测试还没做成（没有空出来的卡）；卡空了重跑同一条命令"
fi
[ -f "$R7/.stamps/setup_ok" ] || fail FAILED_SETUP "旁边的 OFT 包 $R7 没有装好的标记（仿真环境用它的）"

# ---- 2. 每张卡起一个服务（启动前只看一次这张卡的空闲显存）----
stop_servers() { pkill -f "$HERE/serve_batch.py --port" 2>/dev/null || true; }
trap stop_servers EXIT
stop_servers; pkill -f "$HERE/libero_eval_n.py" 2>/dev/null || true; sleep 3
ports=(); i=0
for card in ${V100_CARDS//,/ }; do
  free=$(card_free "$card")
  if [ "${free:-0}" -lt "$NEED" ]; then say "$card 号卡只剩 ${free} MiB，不够 ${NEED} MiB，这次不用它"; continue; fi
  p=$((PORT0 + i)); i=$((i + 1))
  rm -f "$A100_WORK/tmp/server_$p.exit"
  ( cd "$OPENPI_DIR" && CUDA_VISIBLE_DEVICES="$card" "$PI05ENV/bin/python" -X faulthandler "$HERE/serve_batch.py" \
      --port "$p" --max-batch "$MAXB" --env LIBERO \
      > "$A100_WORK/logs/server_${p}_card${card}_$(date +%Y%m%d_%H%M%S).log" 2>&1
    echo $? > "$A100_WORK/tmp/server_$p.exit" ) 8>&- &
  ports+=("$p")
  say "$card 号卡（空闲 ${free} MiB）起服务，端口 $p"
  sleep 30                                         # 错开读权重
done
[ "${#ports[@]}" -gt 0 ] || fail WAITING_GPU "没有一张卡够 ${NEED} MiB 显存，等卡空出来后重跑同一条命令"
set_status SERVER "加载模型并编译：端口 ${ports[*]}"
healthy() { curl -s -m 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$1/healthz" | grep -q 200; }
up=()
for p in "${ports[@]}"; do
  n=0
  until healthy "$p"; do
    if [ -f "$A100_WORK/tmp/server_$p.exit" ]; then break; fi
    n=$((n + 1)); [ "$n" -gt 720 ] && break          # 这台机器 CPU 慢，编译几档批大小给足 60 分钟
    sleep 5
  done
  log=$(ls -t "$A100_WORK"/logs/server_${p}_*.log | head -n1)
  grep -h "BATCH_SELFTEST\|BATCH_WARMUP" "$log" | tail -n 7
  if healthy "$p"; then up+=("$p"); else say "端口 $p 的服务没起来，最后几行："; tail -n 20 "$log" | cut -c1-300; fi
done
[ "${#up[@]}" -gt 0 ] || fail FAILED_SERVER "π0.5 服务都没起来"
say "π0.5 服务就绪：端口 ${up[*]}"

# ---- 3. 并发评测 ----
cores=$(nproc)
JOBS="${V100_JOBS:-0}"; [ "$JOBS" = 0 ] && JOBS=$(( cores > 14 ? cores - 8 : 6 ))
set_status EVAL "并发评测开始：$JOBS 个仿真进程，服务端口 ${up[*]}"
rc=0
"$PI05ENV/bin/python" "$HERE/pool_n.py" --plan "$PLAN" --ports "$(IFS=,; echo "${up[*]}")" --jobs "$JOBS" --tag "$TAG" \
  --per-server 64 --work "$A100_WORK" --extra "" || rc=$?
stop_servers

# ---- 4. 汇总、打包 ----
set_status PACKING "打包结果"
pack
if [ "$rc" = 0 ]; then
  set_status COMPLETE "评测全部完成"
  say "全部完成。把 $A100_WORK/ur5_vla_results_v100pi05_*.tar.gz 里最新的一个和它的 .sha256 发回。"
else
  set_status DONE_WITH_FAILURES "有没做完的单元（pool_n.py 退出码 $rc）；重跑同一条命令只补没做完的"
  say "有没做完的单元。结果包照样发回；重跑同一条命令只补没做完的部分。"
  exit 1
fi
