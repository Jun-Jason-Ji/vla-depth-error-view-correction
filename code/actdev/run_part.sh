#!/usr/bin/env bash
# 动作偏差测量的一个部分：bash run_part.sh oft | pi05
#   每张够显存的卡起一个策略服务 -> pool_a.py 并发跑 -> 记录在本目录的 work_<部分>/ 里
# 不改、不写旁边两个评测包的记录。中断后重跑：已有记录的回合不重做。
#   V100_CARDS=3,4,5,6   用哪些卡（启动前每张卡只看一次空闲显存，够就用，不够这张卡就不用）
#   AD_JOBS=0            同时跑的仿真进程数，0 = CPU 线程数减 8
#   AD_SEED=1            π0.5：同一帧的几次请求用同一份噪声（serve_batch_a.py）；0 = 用原来的 serve_batch.py
set -uo pipefail
AD="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${AD_ROOT:-$(cd "$AD/.." && pwd)}"
PART="${1:?用法：bash run_part.sh oft|pi05}"
export V100_CARDS="${V100_CARDS:-3,4,5,6}"
case "$PART" in
  oft)  PACK="$ROOT/ur5_vla_v100_r7";   NEED="${AD_NEED_MIB:-18000}"; TAG=openvla_oft; EXTRA="--replan 8 --resize 256 --send-suite"; export AD_SEED=0 ;;
  pi05) PACK="$ROOT/ur5_vla_v100_pi05"; NEED="${AD_NEED_MIB:-16000}"; TAG=pi05_libero; EXTRA=""; export AD_SEED="${AD_SEED:-1}" ;;
  *) echo "用法：bash run_part.sh oft|pi05"; exit 2 ;;
esac
source "$PACK/v100/env.sh"
W="$AD/work_$PART"; mkdir -p "$W/logs" "$W/tmp"
exec 8>"$W/.lock"
flock -n 8 || { echo "[ad] 这个部分已经在跑，不重复启动"; exit 0; }
exec > >(tee -a "$W/logs/run_$(date +%Y%m%d_%H%M%S).log") 2>&1
say() { echo "[ad-$PART $(date '+%F %T')] $*"; }
st() { printf '{"state": "%s", "detail": "%s", "updated_at": "%s"}\n' "$1" "$2" "$(date '+%F %T')" > "$W/STATUS.json.tmp" && mv "$W/STATUS.json.tmp" "$W/STATUS.json"; }
fail() { st "$1" "$2"; say "$2"; exit 1; }
PORT0="${AD_PORT:-8965}"; [ "$PART" = pi05 ] && PORT0=$((PORT0 + 10))
for f in libero_eval.py libero_eval_x.py libero_eval_m.py libero_eval_n.py serve_batch.py sim_py.sh; do
  [ -f "$PACK/v100/$f" ] || fail FAILED_SETUP "缺文件 $PACK/v100/$f"
done

start_server() {   # 卡号 端口
  if [ -n "${AD_TEST_SERVER:-}" ]; then          # 只在本机自检时用：替身服务
    PYTHONPATH="$OPENPI_CLIENT" $AD_TEST_SERVER "$AD" "$PACK/v100" --port "$2"
  elif [ "$PART" = oft ]; then
    CUDA_VISIBLE_DEVICES="$1" PYTHONPATH="$OPENPI_CLIENT" "$OFTENV/bin/python" -X faulthandler "$PACK/v100/oft_server.py" --port "$2" \
      --repo "$BUNDLE/vendor/openvla-oft" --ckpt "$OFT_CKPT" ${OFT_SERVER_EXTRA:-}
  elif [ "$AD_SEED" = 1 ]; then
    cd "$OPENPI_DIR" && CUDA_VISIBLE_DEVICES="$1" "$PI05ENV/bin/python" -X faulthandler "$AD/serve_batch_a.py" "$PACK/v100" \
      --port "$2" --max-batch "${PI05_MAX_BATCH:-16}" --env LIBERO
  else
    cd "$OPENPI_DIR" && CUDA_VISIBLE_DEVICES="$1" "$PI05ENV/bin/python" -X faulthandler "$PACK/v100/serve_batch.py" \
      --port "$2" --max-batch "${PI05_MAX_BATCH:-16}" --env LIBERO
  fi
}
PIDS=()
stop_servers() { for p in "${PIDS[@]:-}"; do [ -n "$p" ] && pkill -TERM -P "$p" 2>/dev/null; [ -n "$p" ] && kill "$p" 2>/dev/null; done; true; }
trap stop_servers EXIT
ports=(); i=0
for card in ${V100_CARDS//,/ }; do
  free=$(card_free "$card")
  if [ "${free:-0}" -lt "$NEED" ]; then say "$card 号卡只剩 ${free} MiB，不够 ${NEED} MiB，这次不用它"; continue; fi
  p=$((PORT0 + i)); i=$((i + 1))
  rm -f "$W/tmp/server_$p.exit"
  ( start_server "$card" "$p" > "$W/logs/server_${p}_card${card}_$(date +%Y%m%d_%H%M%S).log" 2>&1
    echo $? > "$W/tmp/server_$p.exit" ) 8>&- &
  PIDS+=($!); ports+=("$p")
  say "$card 号卡（空闲 ${free} MiB）起服务，端口 $p"
  sleep "${AD_STAGGER:-30}"
done
[ "${#ports[@]}" -gt 0 ] || fail WAITING_GPU "没有一张卡够 ${NEED} MiB 显存；卡空了重跑同一条命令"
st SERVER "加载模型：端口 ${ports[*]}"
healthy() { curl -s -m 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$1/healthz" | grep -q 200; }
up=()
for p in "${ports[@]}"; do
  n=0
  until healthy "$p"; do
    [ -f "$W/tmp/server_$p.exit" ] && break
    n=$((n + 1)); [ "$n" -gt 720 ] && break
    sleep 5
  done
  log=$(ls -t "$W"/logs/server_${p}_*.log | head -n1)
  grep -h "BATCH_SELFTEST\|BATCH_WARMUP\|OFT_SELFTEST" "$log" | tail -n 7
  if healthy "$p"; then up+=("$p"); else say "端口 $p 的服务没起来，最后几行："; tail -n 20 "$log" | cut -c1-300; fi
done
[ "${#up[@]}" -gt 0 ] || fail FAILED_SERVER "策略服务都没起来"
say "服务就绪：端口 ${up[*]}"

cores=$(nproc)
JOBS="${AD_JOBS:-0}"; [ "$JOBS" = 0 ] && JOBS=$(( cores > 14 ? cores - 8 : 6 ))
st EVAL "开始：$JOBS 个仿真进程，服务端口 ${up[*]}"
if [ -n "${AD_TEST_SERVER:-}" ]; then PY="$SIMENV"; elif [ "$PART" = oft ]; then PY="$OFTENV"; else PY="$PI05ENV"; fi
rc=0
AD_SIM_PY="$PACK/v100/sim_py.sh" AD_EVAL_DIR="$PACK/v100" "$PY/bin/python" "$AD/pool_a.py" --plan "${AD_PLAN:-$AD/jobs_$PART.txt}" \
  --ports "$(IFS=,; echo "${up[*]}")" --jobs "$JOBS" --tag "$TAG" --per-server 64 --work "$W" --extra "$EXTRA ${AD_EXTRA:-}" || rc=$?
stop_servers
if [ "$rc" = 0 ]; then st COMPLETE "这个部分全部完成"; say "全部完成"; else
  st DONE_WITH_FAILURES "有没做完的单元（pool_a.py 退出码 $rc）；重跑同一条命令只补没做完的"; say "有没做完的单元"; exit 1; fi
