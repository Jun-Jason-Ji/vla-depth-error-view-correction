#!/usr/bin/env bash
# LIBERO 仿真评测的唯一入口。可重复运行：做完的部分跳过，中断后重跑同一条命令接着做。
#
#   准备仿真（不用显卡）-> 下载 π0.5 的 LIBERO 权重（不用显卡）-> 排队等显卡
#   -> 启动策略服务 -> 冒烟测试（1 个回合）-> 按 eval_plan.txt 逐行评测 -> 汇总、打包
#
# 可调的环境变量：
#   A100_WAIT_FILE=<文件>   先等这个文件出现再去排显卡
#   A100_IDLE_SECS=0        显卡空闲后再多等这么多秒才开始（默认不等）
#   A100_IDLE_MIB=2000      占用低于这个数算空闲
#   A100_WORKERS=6          同时跑几个仿真进程（只用 CPU；推理都发给同一个策略服务）
#   A100_PLAN=<文件>        评测计划，默认 a100/eval_plan.txt
#   A100_PORT=8765          策略服务端口
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
source "$HERE/sim_env.sh"
cd "$A100_WORK"

exec 9>"$A100_WORK/.run_eval.lock"
if ! flock -n 9; then
  echo "[run_eval] 另一个 run_eval.sh 已在运行，本次不重复启动。"
  exit 0
fi
LOG="$A100_WORK/logs/run_eval_$(date +%Y%m%d_%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1
say() { echo "[run_eval $(date '+%F %T')] $*"; }
IDLE_SECS="${A100_IDLE_SECS:-0}"
IDLE_MIB="${A100_IDLE_MIB:-2000}"
WORKERS="${A100_WORKERS:-6}"
PLAN="${A100_PLAN:-$HERE/eval_plan.txt}"
PORT="${A100_PORT:-8765}"
CKPT="gs://openpi-assets/checkpoints/pi05_libero"
TAG="pi05_libero"
fail() { set_status "$1" "$2"; say "$2"; bash "$HERE/pack_results.sh" || true; exit 1; }

# ---- 1. 安装（openpi 已装好时两步都直接跳过）----
set_status SETUP "检查 openpi 环境"
bash "$HERE/setup.sh" || fail FAILED_SETUP "openpi 环境检查失败，见 $LOG"
set_status SIM_SETUP "准备 LIBERO 仿真"
bash "$HERE/sim_setup.sh" || fail FAILED_SIM_SETUP "仿真准备失败，见 $LOG"

# ---- 2. 下载在 LIBERO 上微调好的 π0.5 权重（隐藏显卡，纯下载）----
if [ ! -f .stamps/prefetch_pi05_libero ]; then
  set_status PREFETCH "下载 pi05_libero 权重"
  (cd "$OPENPI_DIR" && CUDA_VISIBLE_DEVICES= "$UV" run --no-sync python -c \
    "from openpi.shared import download; print(download.maybe_download('$CKPT'))") \
    && touch .stamps/prefetch_pi05_libero || fail FAILED_PREFETCH "pi05_libero 权重下载失败，见 $LOG"
fi

# ---- 3. 排队等显卡 ----
if [ -n "${A100_WAIT_FILE:-}" ]; then
  while [ ! -e "$A100_WAIT_FILE" ]; do set_status WAITING_FILE "等 $A100_WAIT_FILE 出现"; sleep 30; done
fi
# 查一次：显卡上没有大任务就直接开始；有才等（默认不要求“连续空闲多久”）
idle=0
while :; do
  used=$(gpu_used)
  if [ "${used:-99999}" -lt "$IDLE_MIB" ]; then
    [ "$idle" -ge "$IDLE_SECS" ] && break
    idle=$((idle + 30))
  else idle=0; fi
  set_status WAITING_GPU "显卡占用 ${used} MiB，等它空出来（已空闲 ${idle}/${IDLE_SECS} 秒）"
  sleep 30
done

# ---- 4. 策略服务 ----
healthy() { "$SIMENV/bin/python" -c "
import urllib.request, sys
try: sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:$PORT/healthz', timeout=5).status == 200 else 1)
except Exception: sys.exit(1)"; }
stop_server() { pkill -f "serve.py --port $PORT" 2>/dev/null || true; }
start_server() {
  local slog="$A100_WORK/logs/server_$(date +%Y%m%d_%H%M%S).log" n=0
  stop_server; sleep 2; rm -f "$A100_WORK/tmp/server.exit"
  set_status SERVER "启动策略服务（加载权重），日志 $slog"
  ( cd "$OPENPI_DIR" && "$UV" run --no-sync python "$HERE/serve.py" --port "$PORT" --env LIBERO > "$slog" 2>&1
    echo $? > "$A100_WORK/tmp/server.exit" ) 9>&- &
  until healthy; do
    if [ -f "$A100_WORK/tmp/server.exit" ]; then say "策略服务退出了："; tail -n 25 "$slog"; return 1; fi
    n=$((n + 1)); [ "$n" -gt 360 ] && { say "策略服务 30 分钟没有就绪"; tail -n 25 "$slog"; return 1; }
    sleep 5
  done
  say "策略服务就绪，显卡占用 $(gpu_used) MiB"
}
trap stop_server EXIT
start_server || fail FAILED_SERVER "策略服务没有启动成功，见 $LOG"

# ---- 5. 冒烟测试：1 个回合，同时让服务端完成第一次编译 ----
if [ ! -f .stamps/eval_smoke ]; then
  set_status SMOKE "冒烟测试：libero_object 任务 0，1 个回合"
  if sim_run "$HERE/libero_eval.py" --suite libero_object --tasks 0 --trials 1 --port "$PORT" \
       --tag smoke --out "$A100_WORK/results/eval_smoke" ${A100_EVAL_EXTRA:-} > "$A100_WORK/logs/eval/smoke.log" 2>&1 &&
     ! grep -q '"error": "' "$A100_WORK/results/eval_smoke"/*.jsonl; then
    tail -n 1 "$A100_WORK/logs/eval/smoke.log"; touch .stamps/eval_smoke
  else
    tail -n 30 "$A100_WORK/logs/eval/smoke.log"
    cat "$A100_WORK/results/eval_smoke"/*.jsonl 2>/dev/null | tail -n 2
    fail FAILED_SMOKE "冒烟测试没有通过，见上面的输出"
  fi
fi

# ---- 6. 按计划逐行评测 ----
failed=()
total=$(grep -cvE '^\s*(#|$)' "$PLAN")
k=0
while read -r suite camera trials <&3; do
  case "$suite" in ''|\#*) continue ;; esac
  k=$((k + 1))
  name="${suite}__${camera}"
  [ -f ".stamps/eval_${name}_${trials}" ] && continue
  healthy || start_server || { failed+=("$name(服务)"); break; }
  set_status EVAL "第 $k/$total 项：$suite 相机 $camera，每任务 $trials 回合，$WORKERS 个进程"
  say "开始 $name（$k/$total）"
  rm -f "$A100_WORK/tmp"/worker_*.rc
  pids=()
  for i in $(seq 0 $((WORKERS - 1))); do
    ( sim_run "$HERE/libero_eval.py" --suite "$suite" --camera "$camera" --trials "$trials" --port "$PORT" \
        --tag "$TAG" --shard "$i/$WORKERS" --out "$EVAL_DIR" ${A100_EVAL_EXTRA:-} > "$A100_WORK/logs/eval/${name}_w$i.log" 2>&1
      echo $? > "$A100_WORK/tmp/worker_$i.rc" ) 9>&- 3<&- &
    pids+=($!)
  done
  wait "${pids[@]}"          # 只等仿真进程；策略服务也是后台进程，不能一起等
  bad=0
  for i in $(seq 0 $((WORKERS - 1))); do [ "$(cat "$A100_WORK/tmp/worker_$i.rc" 2>/dev/null)" = 0 ] || bad=1; done
  got=$(cat "$EVAL_DIR/${name}"__w*.jsonl 2>/dev/null | grep -c '"error": null')
  if [ "$bad" = 0 ] && [ "$got" -ge $((trials * 10)) ]; then
    touch ".stamps/eval_${name}_${trials}"
  else
    failed+=("$name"); say "$name 没有做完：有效回合 $got，进程有失败=$bad"
    tail -n 5 "$A100_WORK/logs/eval/${name}"_w0.log
  fi
  python3 "$HERE/aggregate.py" "$EVAL_DIR" "$A100_WORK/results/eval_summary.json" | tail -n 3
done 3< "$PLAN"
stop_server

# ---- 7. 汇总、打包 ----
python3 "$HERE/aggregate.py" "$EVAL_DIR" "$A100_WORK/results/eval_summary.json"
set_status PACKING "打包结果"
bash "$HERE/pack_results.sh" || failed+=("pack")
if [ ${#failed[@]} -eq 0 ]; then
  set_status COMPLETE "评测全部完成"
  say "全部完成。把 $A100_WORK/ur5_vla_results_*.tar.gz 里最新的一个发回。"
else
  set_status "DONE_WITH_FAILURES" "未完成: ${failed[*]}"
  say "有未完成的项: ${failed[*]}。结果包照样发回；重跑同一条命令只补未完成的部分。"
  exit 1
fi
