# 每个脚本都先 source 这个文件。运行中写出的所有东西都放在一个目录 $A100_WORK 下
# （默认就是包目录），因为容器重启可能清掉 /root、/tmp 等位置。
BUNDLE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export A100_WORK="${A100_WORK:-$BUNDLE}"
export UV="$A100_WORK/tool/bin/uv"
export OPENPI_DIR="$A100_WORK/openpi"
export UV_CACHE_DIR="$A100_WORK/cache/uv"
export UV_PYTHON_INSTALL_DIR="$A100_WORK/cache/uv_python"
export PIP_CACHE_DIR="$A100_WORK/cache/pip"
export XDG_CACHE_HOME="$A100_WORK/cache"
export HF_HOME="$A100_WORK/cache/hf"
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export OPENPI_DATA_HOME="$A100_WORK/cache/openpi"     # 预训练权重下载到这里
export TMPDIR="$A100_WORK/tmp"
export GIT_LFS_SKIP_SMUDGE=1
# 这台机器连不上 GitHub：lerobot 用包里自带的副本（setup.sh 写出 gitconfig 后生效），
# Python 用机器上已有的 3.11，不让 uv 去 GitHub 下载
# 容器里的 git 是旧版（2.32 之前不认 GIT_CONFIG_GLOBAL），所以同时走 XDG_CONFIG_HOME，两者指向同一个文件
export XDG_CONFIG_HOME="$A100_WORK/config"
export GIT_CONFIG_GLOBAL="$XDG_CONFIG_HOME/git/config"
export UV_PYTHON_DOWNLOADS=never
export XLA_PYTHON_CLIENT_PREALLOCATE=false            # 按需分配显存，量到的才是真实占用
export WANDB_MODE=disabled
export PYTHONUNBUFFERED=1 PYTHONUTF8=1 TOKENIZERS_PARALLELISM=false HF_HUB_DISABLE_TELEMETRY=1
mkdir -p "$A100_WORK"/{logs,results,.stamps,tmp,cache/uv,cache/pip,cache/hf,cache/openpi}

# 状态文件：bash a100/status.sh 读它
set_status() {
  printf '{"state": "%s", "detail": "%s", "updated_at": "%s"}\n' "$1" "${2:-}" "$(date '+%F %T')" \
    > "$A100_WORK/STATUS.json.tmp" && mv "$A100_WORK/STATUS.json.tmp" "$A100_WORK/STATUS.json"
}
gpu_used() { nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -n1 | tr -d ' '; }
gpu_free() { nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -n1 | tr -d ' '; }
