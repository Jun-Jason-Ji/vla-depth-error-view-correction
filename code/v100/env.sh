# V100 机器上第七轮（OpenVLA-OFT）用的环境。每个脚本都先 source 这个文件。
# 所有东西都在包目录里（默认 /data3/jason/ur5_vla_v100_r7）：Python、仿真环境、OFT 环境、权重、结果、日志。
# 显卡只用 5 号和 6 号（这台机器的规定），任何进程都显式设置 CUDA_VISIBLE_DEVICES。
BUNDLE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export A100_WORK="${V100_WORK:-$BUNDLE}"            # 名字沿用 A100 的脚本（pool.py 读它）
export V100_CARDS="${V100_CARDS:-5,6}"
case ",$V100_CARDS," in *,[!56],*|*,[0-9][0-9]*) [ -n "${V100_LOCAL_TEST:-}" ] || { echo "只能用 5 号和 6 号卡：V100_CARDS=$V100_CARDS"; exit 9; } ;; esac
export PY311="$A100_WORK/python/bin/python3.11"
export SIMENV="$A100_WORK/simenv" OFTENV="$A100_WORK/oftenv"
export LIBERO_ROOT="$A100_WORK/LIBERO"
export LIBERO_CONFIG_PATH="$A100_WORK/config/libero"
export OFT_CKPT="$A100_WORK/models/openvla-7b-oft-finetuned-libero-spatial-object-goal-10"
export OPENPI_CLIENT="$BUNDLE/vendor/openpi_client_src"
export EVAL_DIR="$A100_WORK/results/eval"
export TMPDIR="$A100_WORK/tmp" XDG_CACHE_HOME="$A100_WORK/cache" HF_HOME="$A100_WORK/cache/hf"
export PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
export PIP_INDEX_URL="${V100_PIP_INDEX:-https://pypi.tuna.tsinghua.edu.cn/simple}"
export WANDB_MODE=disabled HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 TOKENIZERS_PARALLELISM=false
mkdir -p "$A100_WORK"/{logs/eval,results/eval,.stamps,tmp,cache,config/libero}

set_status() {
  printf '{"state": "%s", "detail": "%s", "updated_at": "%s"}\n' "$1" "${2:-}" "$(date '+%F %T')" \
    > "$A100_WORK/STATUS.json.tmp" && mv "$A100_WORK/STATUS.json.tmp" "$A100_WORK/STATUS.json"
}
card_free() { nvidia-smi -i "$1" --query-gpu=memory.free --format=csv,noheader,nounits | head -n1 | tr -d ' '; }
card_used() { nvidia-smi -i "$1" --query-gpu=memory.used --format=csv,noheader,nounits | head -n1 | tr -d ' '; }
disk_free_gb() { df -Pk "$A100_WORK" | awk 'NR == 2 {print int($4 / 1048576)}'; }
