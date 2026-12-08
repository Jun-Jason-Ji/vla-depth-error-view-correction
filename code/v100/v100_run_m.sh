#!/usr/bin/env bash
# 第七轮在 V100 上的入口（只用 5 号、6 号卡）：
#   后台下载权重 -> 装环境 -> 等权重 -> 每张卡起一个 OpenVLA-OFT 服务 -> pool.py 并发评测 -> 汇总、打包
# 中断后重跑同一条命令：装好的跳过，已有记录的回合不重做。
#   V100_JOBS=0      同时跑的仿真进程数，0 = CPU 线程数减 8
#   V100_PLAN=…      评测计划，默认 eval_plan7.txt
#   V100_NEED_MIB=18000  每张卡要的显存；启动前只看一次，够就用这张卡，不够这张卡就先不用
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
cd "$A100_WORK"
exec 8>"$A100_WORK/.v100_run.lock"
flock -n 8 || { echo "[v100] 另一个 v100_run.sh 已在运行，本次不重复启动。"; exit 0; }
LOG="$A100_WORK/logs/v100_run_$(date +%Y%m%d_%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1
say() { echo "[v100 $(date '+%F %T')] $*"; }
PLAN="${V100_PLAN:-$HERE/eval_plan11o.txt}"
NEED="${V100_NEED_MIB:-18000}"
TAG="${V100_TAG:-openvla_oft}"
PORT0="${V100_PORT:-8765}"
pack() { "$OFTENV/bin/python" "$HERE/aggregate.py" "$EVAL_DIR" "$A100_WORK/results/eval_summary.json" 2>/dev/null || true
         bash "$HERE/v100_pack.sh" || true; }
fail() { set_status "$1" "$2"; say "$2"; pack; exit 1; }

# ---- 1. 磁盘：权重 15.5 GB + 环境约 8 GB + 余量 ----
if [ ! -f .stamps/setup_ok ] || [ ! -f .stamps/weights_ok ]; then
  have=$(( $(disk_free_gb) + $(du -sk "$A100_WORK/models" "$A100_WORK/oftenv" "$A100_WORK/simenv" 2>/dev/null | awk '{s += $1} END {print int(s / 1048576)}') ))
  [ "$have" -ge 26 ] || fail FAILED_SETUP "磁盘不够：$(df -Ph "$A100_WORK" | awk 'NR == 2 {print $6}') 可用约 $have GB，需要约 26 GB"
fi

# ---- 2. 权重在后台下载，同时装环境 ----
WPID=""
if [ ! -f .stamps/weights_ok ]; then
  set_status SETUP "下载权重（后台）并安装环境"
  bash "$HERE/v100_weights.sh" > "$A100_WORK/logs/weights.log" 2>&1 8>&- &
  WPID=$!
  say "权重在后台下载（约 15.5 GB），进度：tail $A100_WORK/logs/weights.log"
fi
bash "$HERE/v100_setup.sh" 8>&- || fail FAILED_SETUP "环境没有装好，见上面的输出"
while [ ! -f .stamps/weights_ok ]; do
  [ -f .stamps/weights_failed ] && fail FAILED_SETUP "权重没有下好：$(tail -n 2 "$A100_WORK/logs/weights.log" | tr '\n' ' ')"
  [ -n "$WPID" ] && ! kill -0 "$WPID" 2>/dev/null && [ ! -f .stamps/weights_ok ] && fail FAILED_SETUP "权重下载进程退出了，见 logs/weights.log"
  set_status SETUP "环境已装好，等权重下载：$(ls .stamps/oftw 2>/dev/null | wc -l)/$(wc -l < "$HERE/oft_weights.sha256") 个文件，$(du -sh "$OFT_CKPT" 2>/dev/null | cut -f1)"
  sleep 30
done
say "环境和权重都好了"

# ---- 3. 每张卡起一个 OFT 服务（启动前只看一次这张卡的空闲显存） ----
stop_servers() { pkill -f "$HERE/oft_server.py --port" 2>/dev/null || true; }
trap stop_servers EXIT
stop_servers; pkill -f "$HERE/libero_eval_m.py" 2>/dev/null || true; sleep 3
ports=(); i=0
for card in ${V100_CARDS//,/ }; do
  free=$(card_free "$card")
  if [ "${free:-0}" -lt "$NEED" ]; then say "$card 号卡只剩 ${free} MiB，不够 ${NEED} MiB，这次不用它"; continue; fi
  p=$((PORT0 + i)); i=$((i + 1))
  rm -f "$A100_WORK/tmp/server_$p.exit"
  ( CUDA_VISIBLE_DEVICES="$card" PYTHONPATH="$OPENPI_CLIENT" "$OFTENV/bin/python" -X faulthandler "$HERE/oft_server.py" --port "$p" \
      --repo "$BUNDLE/vendor/openvla-oft" --ckpt "$OFT_CKPT" ${OFT_SERVER_EXTRA:-} \
      > "$A100_WORK/logs/server_${p}_card${card}_$(date +%Y%m%d_%H%M%S).log" 2>&1
    echo $? > "$A100_WORK/tmp/server_$p.exit" ) 8>&- &
  ports+=("$p")
  say "$card 号卡（空闲 ${free} MiB）起服务，端口 $p"
  sleep 30                                         # 错开读权重
done
[ "${#ports[@]}" -gt 0 ] || fail WAITING_GPU "5、6 号卡都不够 ${NEED} MiB 显存，等卡空出来后重跑同一条命令"
set_status SERVER "加载模型：端口 ${ports[*]}"
healthy() { curl -s -m 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$1/healthz" | grep -q 200; }
up=()
for p in "${ports[@]}"; do
  n=0
  until healthy "$p"; do
    if [ -f "$A100_WORK/tmp/server_$p.exit" ]; then break; fi
    n=$((n + 1)); [ "$n" -gt 360 ] && break
    sleep 5
  done
  log=$(ls -t "$A100_WORK"/logs/server_${p}_*.log | head -n1)
  grep -h "OFT_ENV\|OFT_SELFTEST" "$log" | tail -n 5
  if healthy "$p"; then up+=("$p"); else say "端口 $p 的服务没起来，最后几行："; tail -n 20 "$log"; fi
done
[ "${#up[@]}" -gt 0 ] || fail FAILED_SERVER "OFT 服务都没起来"
say "OFT 服务就绪：端口 ${up[*]}"

# ---- 4. 并发评测 ----
cores=$(nproc)
JOBS="${V100_JOBS:-0}"; [ "$JOBS" = 0 ] && JOBS=$(( cores > 14 ? cores - 8 : 6 ))
set_status EVAL "并发评测开始：$JOBS 个仿真进程，服务端口 ${up[*]}"
rc=0
"$OFTENV/bin/python" "$HERE/pool_m.py" --plan "$PLAN" --ports "$(IFS=,; echo "${up[*]}")" --jobs "$JOBS" --tag "$TAG" \
  --per-server 64 --work "$A100_WORK" --extra "--replan 8 --resize 256 --send-suite" || rc=$?
stop_servers

# ---- 5. 汇总、打包 ----
set_status PACKING "打包结果"
pack
if [ "$rc" = 0 ]; then
  set_status COMPLETE "评测全部完成"
  say "全部完成。把 $A100_WORK/ur5_vla_results_*.tar.gz 里最新的一个和它的 .sha256 发回。"
else
  set_status DONE_WITH_FAILURES "有没做完的单元（pool.py 退出码 $rc）；重跑同一条命令只补没做完的"
  say "有没做完的单元。结果包照样发回；重跑同一条命令只补没做完的部分。"
  exit 1
fi
