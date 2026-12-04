#!/usr/bin/env bash
# 安装 openpi。只用 CPU、磁盘和网络，可以在显卡被别的任务占用时运行。
# 成功后写 .stamps/setup_ok，再次运行直接跳过。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
cd "$A100_WORK"
if [ -f .stamps/setup_ok ]; then echo "[setup] 已装好，跳过"; exit 0; fi
MIRROR=https://pypi.tuna.tsinghua.edu.cn/simple

# 1. uv（openpi 用它管理环境），装在包目录自己的小环境里，不动系统 Python
if [ ! -x "$UV" ]; then
  python3 -m venv "$A100_WORK/tool"
  "$A100_WORK/tool/bin/pip" install --quiet uv || "$A100_WORK/tool/bin/pip" install --quiet -i "$MIRROR" uv
fi
"$UV" --version

# 2. 代码。这台机器连不上 GitHub，openpi 和它依赖的 lerobot 都用随包带来的副本。
#    openpi：提交 215abfb2（2026-08-24），在本机从 GitHub 取得
if [ ! -f "$OPENPI_DIR/pyproject.toml" ]; then
  rm -rf "$OPENPI_DIR" && mkdir -p "$OPENPI_DIR"
  tar -C "$OPENPI_DIR" -xzf "$A100_WORK/vendor/openpi_git.tar.gz"
  git -C "$OPENPI_DIR" checkout -q -f HEAD
fi
#    lerobot：分卷上传，放在 /home/project 或包目录都可以
if [ ! -f "$A100_WORK/vendor/lerobot.git/HEAD" ]; then
  PARTS=""
  for d in "$A100_WORK" "$A100_WORK/.." "${A100_PARTS_DIR:-$A100_WORK}"; do
    if ls "$d"/ur5_vla_lerobot_20261127.part* > /dev/null 2>&1; then PARTS="$(cd "$d" && pwd)"; break; fi
  done
  if [ -z "$PARTS" ]; then
    echo "[setup] 找不到 ur5_vla_lerobot_20261127.part00 / part01，请上传到 /home/project 后重跑"; exit 2
  fi
  (cd "$PARTS" && sha256sum -c "$A100_WORK/vendor/lerobot_parts.sha256")
  cat "$PARTS"/ur5_vla_lerobot_20261127.part* | tar -C "$A100_WORK/vendor" -xf -
fi
git config --file "$A100_WORK/vendor/lerobot.git/config" uploadpack.allowAnySHA1InWant true
if [ ! -f "$A100_WORK/vendor/dlimp.git/HEAD" ]; then
  tar -C "$A100_WORK/vendor" -xzf "$A100_WORK/vendor/dlimp_git.tar.gz"
fi
mkdir -p "$(dirname "$GIT_CONFIG_GLOBAL")"
{
  printf '[url "file://%s/vendor/lerobot.git"]\n\tinsteadOf = https://github.com/huggingface/lerobot\n' "$A100_WORK"
  printf '[url "file://%s/vendor/dlimp.git"]\n\tinsteadOf = https://github.com/kvablack/dlimp\n' "$A100_WORK"
  printf '[safe]\n\tdirectory = *\n'
} > "$GIT_CONFIG_GLOBAL"
git --version
SEEN="$(git ls-remote https://github.com/huggingface/lerobot HEAD)"
echo "$SEEN"
case "$SEEN" in
  0cf864870cf29f4738d3ade893e6fd13fbd7cdb5*) echo "[setup] lerobot 来自包内副本" ;;
  *) echo "[setup] git 没有使用包内的 lerobot 副本（地址改写未生效），停止"; exit 3 ;;
esac
cd "$OPENPI_DIR"
git rev-parse HEAD | tee "$A100_WORK/logs/openpi_commit.txt"

# 3. 依赖，按仓库锁定的版本装。
#    rerun-sdk（lerobot 的可视化工具）只有 glibc 2.31 以上的安装包，这台机器是 2.28，装不了；
#    训练和推理的代码路径不导入它，所以跳过。
export UV_PYTHON="$(command -v python3)"
SKIP="--no-install-package rerun-sdk"
export UV_HTTP_TIMEOUT=600          # 这台机器到 PyPI 很慢，默认 30 秒会超时
export UV_CONCURRENT_DOWNLOADS=4
git checkout -q -- uv.lock pyproject.toml          # 还原上一次失败的重试可能改动过的锁定文件
ok=0
for try in 1 2 3; do                # 已下完的包留在缓存里，重试只补没下完的
  if "$UV" sync --frozen $SKIP; then ok=1; break; fi
  echo "[setup] 第 $try 次安装没有完成，重试"
done
if [ "$ok" = 0 ]; then
  # 版本仍然用锁定文件里的，只是改从清华镜像下载
  echo "[setup] 直连 PyPI 三次都没装完，改从镜像 $MIRROR 按同样的版本安装"
  "$UV" export --frozen --no-hashes --no-emit-package rerun-sdk -o "$A100_WORK/tmp/requirements_locked.txt" > /dev/null
  "$UV" venv --allow-existing
  "$UV" pip install -r "$A100_WORK/tmp/requirements_locked.txt" --default-index "$MIRROR"
  echo mirror > "$A100_WORK/logs/used_mirror.txt"
fi
"$UV" pip freeze > "$A100_WORK/logs/pip_freeze.txt"

# 4. 检查：能导入，能看到显卡（只建立连接，占用几百 MB，随即释放）
"$UV" run --no-sync python - <<'PY'
import jax, openpi
devices = jax.devices()
print("jax", jax.__version__, "devices", devices)
assert any(d.platform == "gpu" for d in devices), "jax 没有看到显卡"
PY
touch "$A100_WORK/.stamps/setup_ok"
echo "SETUP_OK"
