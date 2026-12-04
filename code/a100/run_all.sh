#!/usr/bin/env bash
# 唯一入口。可重复运行：做完的阶段跳过，中断后重跑同一条命令接着做。
#
#   安装 openpi（不用显卡）-> 预先下载权重（不用显卡）-> 排队等显卡空出来
#   -> π0 LoRA 试跑 -> π0.5 LoRA 试跑 -> 打包结果
#
# 可调的环境变量：
#   A100_WAIT_FILE=<文件>   先等这个文件出现再去排显卡（例如前一个任务最后写出的结果包）
#   A100_IDLE_SECS=600      显卡连续空闲这么多秒才开始（防止插进别的任务两个阶段之间的空档）
#   A100_IDLE_MIB=2000      占用低于这个数算空闲
#   A100_MODELS="pi0 pi05"  要试跑的模型
#   A100_BATCHES="32 16 8"  显存不够时依次改用更小的批量
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
cd "$A100_WORK"

exec 9>"$A100_WORK/.run_all.lock"
if ! flock -n 9; then
  echo "[run_all] 另一个 run_all.sh 已在运行，本次不重复启动。"
  exit 0
fi
LOG="$A100_WORK/logs/run_all_$(date +%Y%m%d_%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1
say() { echo "[run_all $(date '+%F %T')] $*"; }
IDLE_SECS="${A100_IDLE_SECS:-600}"
IDLE_MIB="${A100_IDLE_MIB:-2000}"
RESULTS="$A100_WORK/results/memtest.jsonl"
failed=()

# ---- 1. 安装 ----
set_status SETUP "安装 openpi"
if ! bash "$HERE/setup.sh"; then
  set_status FAILED_SETUP "安装失败，见 $LOG"
  say "安装失败。把上面最后 30 行发回；修好后重跑同一条命令。"
  bash "$HERE/pack_results.sh" || true
  exit 1
fi

# ---- 2. 预先下载权重（隐藏显卡，纯下载）----
for m in ${A100_MODELS:-pi0 pi05}; do
  [ -f ".stamps/prefetch_$m" ] && continue
  set_status PREFETCH "下载 $m 的预训练权重"
  url="gs://openpi-assets/checkpoints/${m}_base/params"
  if (cd "$OPENPI_DIR" && CUDA_VISIBLE_DEVICES= "$UV" run --no-sync python -c \
      "from openpi.shared import download; print(download.maybe_download('$url'))"); then
    touch ".stamps/prefetch_$m"
  else
    say "$m 权重预下载失败（试跑时还会再试一次）"
  fi
done

# ---- 3. 排队等显卡 ----
wait_gpu() {   # $1 = 需要连续空闲的秒数
  local need=$1 idle=0 used
  if [ -n "${A100_WAIT_FILE:-}" ]; then
    while [ ! -e "$A100_WAIT_FILE" ]; do
      set_status WAITING_FILE "等 $A100_WAIT_FILE 出现"
      sleep 30
    done
  fi
  while [ "$idle" -lt "$need" ]; do
    used=$(gpu_used)
    if [ "${used:-99999}" -lt "$IDLE_MIB" ]; then idle=$((idle + 30)); else idle=0; fi
    set_status WAITING_GPU "显卡占用 ${used} MiB，已连续空闲 ${idle}/${need} 秒"
    sleep 30
  done
}

# ---- 4. 试跑 ----
run_memtest() {   # $1 = pi0 | pi05
  local m=$1 bs rc peak log watch oom
  if [ -f ".stamps/memtest_$m" ]; then say "$m 试跑已做过，跳过"; return 0; fi
  for bs in ${A100_BATCHES:-32 16 8}; do
    wait_gpu "$IDLE_SECS"
    IDLE_SECS=60                      # 第一次等够之后，后面几次只需短暂确认
    log="$A100_WORK/logs/memtest_${m}_bs${bs}_$(date +%Y%m%d_%H%M%S)"
    set_status "MEMTEST" "$m 批量 $bs，日志 $log.log"
    say "开始 $m 批量 $bs"
    ( while true; do gpu_used; sleep 2; done ) > "$log.mem" 9>&- &
    watch=$!
    (cd "$OPENPI_DIR" && "$UV" run --no-sync python "$HERE/memtest.py" "$m" "$bs") > "$log.log" 2>&1
    rc=$?
    kill "$watch" 2>/dev/null; wait "$watch" 2>/dev/null
    peak=$(sort -n "$log.mem" | tail -n1)
    oom=0; grep -qiE "RESOURCE_EXHAUSTED|out of memory" "$log.log" && oom=1
    printf '{"model": "%s", "batch": %s, "exit_code": %s, "oom": %s, "peak_mib": %s, "log": "%s", "time": "%s"}\n' \
      "$m" "$bs" "$rc" "$oom" "${peak:-0}" "$(basename "$log.log")" "$(date '+%F %T')" >> "$RESULTS"
    rm -rf "$OPENPI_DIR/checkpoints/ur5_memtest_$m"
    say "$m 批量 $bs：退出码 $rc，显存峰值 ${peak:-?} MiB"
    tail -n 5 "$log.log"
    if [ "$rc" = 0 ]; then touch ".stamps/memtest_$m"; return 0; fi
    if [ "$oom" = 0 ]; then say "$m 失败原因不是显存不足，不再换批量重试"; return 1; fi
  done
  return 1
}
for m in ${A100_MODELS:-pi0 pi05}; do
  run_memtest "$m" || failed+=("$m")
done

# ---- 5. 打包 ----
set_status PACKING "打包结果"
bash "$HERE/pack_results.sh" || failed+=("pack")
if [ ${#failed[@]} -eq 0 ]; then
  set_status COMPLETE "全部完成"
  say "全部完成。把 $A100_WORK/ur5_vla_results_*.tar.gz 发回。"
else
  set_status "DONE_WITH_FAILURES" "失败项: ${failed[*]}"
  say "完成但有失败项: ${failed[*]}。结果包照样发回；修好后重跑同一条命令只补未完成的部分。"
  exit 1
fi
