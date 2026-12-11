#!/usr/bin/env bash
# 并发评测的入口。接替顺序脚本 run_eval.sh：已有的记录都保留、不重做，剩下的用很多个仿真进程同时跑。
#
#   停掉还在跑的 run_eval.sh（它正在跑的那几个回合会重做）-> 启动策略服务（默认 2 个）
#   -> pool.py 按 eval_plan.txt、eval_plan2.txt 的顺序并发评测 -> 汇总、打包
#
# 可调的环境变量：
#   A100_SERVERS=2      策略服务个数（每个约 9 GB 显存；我们在这块卡上最多同时 2 个任务）
#   A100_JOBS=0         同时跑的仿真进程数，0 = 按 CPU 核数自动定（每个服务最多带 14 个）
#   A100_PLANS="..."    评测计划文件，默认 eval_plan.txt 和 eval_plan2.txt
#   A100_BATCH=1        改用批量推理的服务 serve_batch.py（只起 1 个，仿真进程数上限 40，另按内存限流）
#   A100_TAG=pi05_libero 写进记录的标签；换一个标签就会当作新的实验重新跑
#   A100_PORT=8765      第一个策略服务的端口，后面的依次加 1
#   A100_NEED_MIB=…     我们自己要的显存。启动前只看一次剩余显存：够就立刻开始，和卡上别人的任务一起跑；
#                       不够才等到够为止。默认：批量服务 20000，普通服务每个 10000，用单目深度再加 3000
#   A100_DEPTH_PORT=8770 单目深度服务的端口。计划里有 mono / monoA 的行才会启动它
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
source "$HERE/sim_env.sh"
cd "$A100_WORK"

exec 8>"$A100_WORK/.run_pool.lock"
if ! flock -n 8; then echo "[run_pool] 另一个 run_pool.sh 已在运行，本次不重复启动。"; exit 0; fi
LOG="$A100_WORK/logs/run_pool_$(date +%Y%m%d_%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1
say() { echo "[run_pool $(date '+%F %T')] $*"; }
SERVERS="${A100_SERVERS:-2}"
PORT0="${A100_PORT:-8765}"
PLANS="${A100_PLANS:-$HERE/eval_plan.txt $HERE/eval_plan2.txt}"
TAG="${A100_TAG:-pi05_libero}"
SERVE=serve.py; PER_SERVER=14
if [ "${A100_BATCH:-0}" = 1 ]; then SERVE=serve_batch.py; SERVERS=1; PER_SERVER="${A100_PER_SERVER:-40}"; fi
# A100_POLICY=oft：第二个模型 OpenVLA-OFT（oft_setup.sh 装好的 oftenv，一个服务逐个请求处理）
if [ "${A100_POLICY:-pi05}" = oft ]; then
  SERVE=oft_server.py; SERVERS=1; PER_SERVER="${A100_PER_SERVER:-40}"; TAG="${A100_TAG:-openvla_oft}"
  export A100_EVAL_EXTRA="--replan 8 --resize 256 --send-suite ${A100_EVAL_EXTRA:-}"
  bash "$HERE/oft_setup.sh" || { set_status FAILED_SETUP "OpenVLA-OFT 环境没有装好，见上面的输出"; exit 1; }
fi
DEPTH_PORT="${A100_DEPTH_PORT:-8770}"
# shellcheck disable=SC2086
if grep -hv '^\s*#' $PLANS | grep -qE '(^|[ +])mono(A)?([ +]|$)'; then USE_DEPTH=1; else USE_DEPTH=0; fi
if [ "$SERVE" = serve_batch.py ]; then NEED=20000; elif [ "$SERVE" = oft_server.py ]; then NEED=18000; else NEED=$((10000 * SERVERS)); fi
[ "$USE_DEPTH" = 1 ] && NEED=$((NEED + 3000))
NEED="${A100_NEED_MIB:-$NEED}"
# 容器内存上限 64 GiB：pool.py 另外按实际内存占用决定能不能再开新的仿真进程（A100_MEM_FRAC，默认 0.75）
fail() { set_status "$1" "$2"; say "$2"; bash "$HERE/pack_results.sh" || true; exit 1; }

[ -f .stamps/sim_ok ] && [ -f .stamps/prefetch_pi05_libero ] || fail FAILED_SETUP "仿真环境或权重还没准备好，先跑 run_eval.sh"

# ---- 1. 接替顺序脚本（都是我们自己的进程）----
if pgrep -f "a100/run_eval.sh" > /dev/null; then
  say "停掉顺序脚本 run_eval.sh，已有记录保留"
  pkill -f "a100/run_eval.sh" || true
fi
pkill -f "a100/libero_eval_n.py" 2>/dev/null || true
pkill -f "a100/(serve(_batch)?|oft_server)\.py --port" 2>/dev/null || true
sleep 5

# ---- 2. 单目深度权重先下载（不用显卡）----
if [ "$USE_DEPTH" = 1 ] && [ ! -f .stamps/prefetch_depth ]; then
  say "下载单目深度模型的权重"
  ( cd "$OPENPI_DIR" && "$UV" run --no-sync python "$HERE/depth_server.py" --prefetch ) 8>&- \
    && touch .stamps/prefetch_depth || say "单目深度权重下载失败，稍后自检会再试一次"
fi

# ---- 3. 显卡：只看一次剩余显存，够我们自己用就立刻开始（和别人的任务并发），不够才等 ----
while :; do
  free=$(gpu_free)
  if [ "${free:-0}" -ge "$NEED" ]; then
    say "显卡剩余 ${free} MiB（占用 $(gpu_used) MiB），我们需要约 ${NEED} MiB，直接开始"
    break
  fi
  set_status WAITING_GPU "显卡剩余 ${free} MiB，不够我们要的 ${NEED} MiB，等别的任务释放"
  sleep 30
done

# ---- 3b. 单目深度服务（计划里有 mono / monoA 才起）；起不来就去掉这些行，其余照跑 ----
stop_depth() { pkill -f "depth_server\.py --port" 2>/dev/null || true; }
if [ "$USE_DEPTH" = 1 ]; then
  stop_depth
  DLOG="$A100_WORK/logs/depth_${DEPTH_PORT}_$(date +%Y%m%d_%H%M%S).log"
  ( cd "$OPENPI_DIR" && exec "$UV" run --no-sync python "$HERE/depth_server.py" --port "$DEPTH_PORT" ) > "$DLOG" 2>&1 8>&- &
  ok=0
  for _ in $(seq 120); do
    grep -q "DEPTH_READY" "$DLOG" 2>/dev/null && { ok=1; break; }
    grep -q "DEPTH_SELFTEST FAIL" "$DLOG" 2>/dev/null && break
    sleep 5
  done
  grep -h "DEPTH_SELFTEST" "$DLOG" | tail -n 1
  if [ "$ok" = 1 ]; then
    export A100_DEPTH_URL="127.0.0.1:$DEPTH_PORT"
    say "单目深度服务就绪：端口 $DEPTH_PORT"
  else
    say "单目深度服务没起来（见 $DLOG 最后几行），这一次去掉计划里的 mono / monoA 行，其余照跑"
    tail -n 15 "$DLOG"
    stop_depth
    filtered=""
    for p in $PLANS; do
      q="$A100_WORK/tmp/$(basename "$p" .txt)_nomono.txt"
      grep -vE '(^|[ +])mono(A)?([ +]|$)' "$p" > "$q"
      filtered="$filtered $q"
    done
    PLANS="$filtered"
  fi
fi

# ---- 4. 策略服务 ----
healthy() { "$SIMENV/bin/python" -c "
import urllib.request, sys
try: sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:$1/healthz', timeout=5).status == 200 else 1)
except Exception: sys.exit(1)"; }
stop_servers() { pkill -f "a100/(serve(_batch)?|oft_server)\.py --port" 2>/dev/null || true; }
trap 'stop_servers; stop_depth 2>/dev/null' EXIT
# 起服务并跑一遍评测。返回：0 全部做完；1 有单元没做完；2 服务没起来；3 服务中途全挂了
round() {
  local serve=$1 servers=$2 per=$3 p n i
  stop_servers; pkill -f "a100/libero_eval_n.py" 2>/dev/null || true; sleep 5
  ports=()
  for i in $(seq 0 $((servers - 1))); do
    p=$((PORT0 + i)); ports+=("$p")
    rm -f "$A100_WORK/tmp/server_$p.exit"
    if [ "$serve" = oft_server.py ]; then
      ( PYTHONPATH="$OPENPI_DIR/packages/openpi-client/src" "$A100_WORK/oftenv/bin/python" -X faulthandler "$HERE/$serve" --port "$p" \
          > "$A100_WORK/logs/server_${p}_$(date +%Y%m%d_%H%M%S).log" 2>&1
        echo $? > "$A100_WORK/tmp/server_$p.exit" ) 8>&- &
    else
    ( cd "$OPENPI_DIR" && "$UV" run --no-sync python -X faulthandler "$HERE/$serve" --port "$p" --env LIBERO         > "$A100_WORK/logs/server_${p}_$(date +%Y%m%d_%H%M%S).log" 2>&1
      echo $? > "$A100_WORK/tmp/server_$p.exit" ) 8>&- &
    fi
    sleep 20                                    # 错开加载，避免两个进程同时读 12 GB 权重
  done
  set_status SERVER "启动 $servers 个策略服务 $serve（加载权重）"
  for p in "${ports[@]}"; do
    n=0
    until healthy "$p"; do
      if [ -f "$A100_WORK/tmp/server_$p.exit" ]; then
        say "端口 $p 的策略服务退出了（退出码 $(cat "$A100_WORK/tmp/server_$p.exit")）"
        tail -n 25 "$(ls -t "$A100_WORK"/logs/server_${p}_*.log | head -n1)"; return 2
      fi
      n=$((n + 1)); [ "$n" -gt 360 ] && { say "端口 $p 的策略服务 30 分钟没有就绪"; return 2; }
      sleep 5
    done
  done
  say "策略服务就绪（$serve）：端口 ${ports[*]}，显卡占用 $(gpu_used) MiB"
  grep -h "BATCH_SELFTEST\|BATCH_WARMUP\|OFT_SELFTEST\|OFT_ENV" "$(ls -t "$A100_WORK"/logs/server_${PORT0}_*.log | head -n1)" 2>/dev/null | tail -n 8
  set_status EVAL "并发评测开始"
  local rc=0
  # shellcheck disable=SC2086
  python3 "$HERE/pool_n.py" --plan $PLANS --ports "$(IFS=,; echo "${ports[*]}")" --jobs "${A100_JOBS:-0}" --tag "$TAG" --per-server "$per" || rc=$?
  if [ "$rc" = 3 ]; then
    say "策略服务中途都挂了（退出码 $(cat "$A100_WORK"/tmp/server_*.exit 2>/dev/null | tr '
' ' ')），日志最后几行："
    tail -n 30 "$(ls -t "$A100_WORK"/logs/server_${PORT0}_*.log | head -n1)" | cut -c1-300
  fi
  return $rc
}

# ---- 5. 并发评测（批量服务出问题时自动退回普通服务，不让算力空着）----
rc=0
round "$SERVE" "$SERVERS" "$PER_SERVER" || rc=$?
if [ "$rc" -ge 2 ] && [ "$SERVE" = serve_batch.py ]; then
  say "批量推理服务不可用，退回 2 个普通服务继续"
  rc=0; round serve.py 2 14 || rc=$?
fi
[ "$rc" -ge 2 ] && fail FAILED_SERVER "策略服务不可用，见 $LOG"
stop_servers; stop_depth

# ---- 6. 汇总、打包 ----
python3 "$HERE/aggregate.py" "$EVAL_DIR" "$A100_WORK/results/eval_summary.json"
set_status PACKING "打包结果"
bash "$HERE/pack_results.sh" || rc=1
if [ "$rc" = 0 ]; then
  set_status COMPLETE "评测全部完成"
  say "全部完成。把 $A100_WORK/ur5_vla_results_*.tar.gz 里最新的一个发回。"
else
  set_status DONE_WITH_FAILURES "有没做完的单元，见日志；重跑同一条命令只补没做完的"
  say "有没做完的单元。结果包照样发回；重跑同一条命令只补没做完的部分。"
  exit 1
fi
