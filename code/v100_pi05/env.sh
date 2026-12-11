# V100 上跑 π0.5（pi05_libero）用的环境。每个脚本都先 source 这个文件。
# 这个包自己的东西（π0.5 的 Python 环境、权重、结果、日志）都在包目录里，默认 /data3/jason/ur5_vla_v100_pi05；
# Python 3.11、仿真环境、LIBERO 直接用旁边已经装好的 OFT 包（ur5_vla_v100_r7），只读不改。
# 显卡只用 3、4、5、6 号（2026-12-08 起这四张都能用），任何进程都显式设置 CUDA_VISIBLE_DEVICES。
BUNDLE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export A100_WORK="${V100_PI05_WORK:-$BUNDLE}"       # 名字沿用 A100 的脚本（pool_n.py 读它）
export R7="${V100_R7:-$(cd "$BUNDLE/.." && pwd)/ur5_vla_v100_r7}"
export V100_CARDS="${V100_CARDS:-3,4,5,6}"
case ",$V100_CARDS," in *,[!3456],*|*,[0-9][0-9]*) [ -n "${V100_LOCAL_TEST:-}" ] || { echo "只能用 3、4、5、6 号卡：V100_CARDS=$V100_CARDS"; exit 9; } ;; esac
export PY311="${V100_PY311:-$R7/python/bin/python3.11}"
export SIMENV="${V100_SIMENV:-$R7/simenv}"
export LIBERO_ROOT="${V100_LIBERO:-$R7/LIBERO}"
export LIBERO_CONFIG_PATH="${V100_LIBERO_CONFIG:-$R7/config/libero}"
export OPENPI_CLIENT="$A100_WORK/openpi/packages/openpi-client/src"
export PI05ENV="$A100_WORK/pi05env"
export OPENPI_DIR="$A100_WORK/openpi"
export OPENPI_DATA_HOME="$A100_WORK/cache/openpi"
export PI05_CKPT="$OPENPI_DATA_HOME/openpi-assets/checkpoints/pi05_libero"
export EVAL_DIR="$A100_WORK/results/eval"
export TMPDIR="$A100_WORK/tmp" XDG_CACHE_HOME="$A100_WORK/cache" HF_HOME="$A100_WORK/cache/hf"
export UV_CACHE_DIR="$A100_WORK/cache/uv" UV_LINK_MODE=hardlink UV_PYTHON_DOWNLOADS=never UV_HTTP_TIMEOUT=600
export PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
export PI05_INDEX="${V100_PIP_INDEX:-https://pypi.tuna.tsinghua.edu.cn/simple}"
export XLA_PYTHON_CLIENT_PREALLOCATE=false          # 显存按需分配，不一上来占满整张卡
export WANDB_MODE=disabled HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 TOKENIZERS_PARALLELISM=false
mkdir -p "$A100_WORK"/{logs/eval,results/eval,.stamps,tmp,cache/uv,cache/openpi}

set_status() {
  printf '{"state": "%s", "detail": "%s", "updated_at": "%s"}\n' "$1" "${2:-}" "$(date '+%F %T')" \
    > "$A100_WORK/STATUS.json.tmp" && mv "$A100_WORK/STATUS.json.tmp" "$A100_WORK/STATUS.json"
}
card_free() { nvidia-smi -i "$1" --query-gpu=memory.free --format=csv,noheader,nounits | head -n1 | tr -d ' '; }
card_used() { nvidia-smi -i "$1" --query-gpu=memory.used --format=csv,noheader,nounits | head -n1 | tr -d ' '; }
disk_free_gb() { df -Pk "$A100_WORK" | awk 'NR == 2 {print int($4 / 1048576)}'; }
# 空闲显存最多的那张卡（只在允许的卡里挑），输出“卡号 空闲MiB”
best_card() {
  local c f bc="" bf=-1
  for c in ${V100_CARDS//,/ }; do
    f=$(card_free "$c"); [ "${f:-0}" -gt "$bf" ] && { bf=$f; bc=$c; }
  done
  echo "$bc $bf"
}
