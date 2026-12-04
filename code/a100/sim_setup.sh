#!/usr/bin/env bash
# 准备 LIBERO 仿真：解开随包带来的源码和资源，建一个小的 Python 环境，找到能用的离屏渲染方式。
# 不用显卡算力。成功后写 .stamps/sim_ok，再次运行直接跳过。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
source "$HERE/sim_env.sh"
cd "$A100_WORK"
if [ -f .stamps/sim_ok ]; then echo "[sim] 已装好，跳过"; exit 0; fi

# 1. LIBERO 源码和资源（提交 8f1084e3；与 openpi 固定的 f78abd68 相比只差数据集下载脚本）
if [ ! -f "$LIBERO_ROOT/.unpacked" ]; then
  PARTS=""
  for d in "$A100_WORK" "$A100_WORK/.." "${A100_PARTS_DIR:-$A100_WORK}"; do
    if ls "$d"/ur5_vla_libero_20261128.part* > /dev/null 2>&1; then PARTS="$(cd "$d" && pwd)"; break; fi
  done
  if [ -z "$PARTS" ]; then
    echo "[sim] 找不到 ur5_vla_libero_20261128.part00 等分卷，请上传到 /home/project 后重跑"; exit 2
  fi
  (cd "$PARTS" && sha256sum -c "$A100_WORK/vendor/libero_parts.sha256")
  rm -rf "$LIBERO_ROOT"
  cat "$PARTS"/ur5_vla_libero_20261128.part* | tar -C "$A100_WORK/vendor" -xzf -
  touch "$LIBERO_ROOT/.unpacked"
fi
L="$LIBERO_ROOT/libero/libero"
printf 'benchmark_root: %s\nbddl_files: %s\ninit_states: %s\nassets: %s\ndatasets: %s\n' \
  "$L" "$L/bddl_files" "$L/init_files" "$L/assets" "$A100_WORK/tmp" > "$LIBERO_CONFIG_PATH/config.yaml"

# 2. 仿真用的 Python 环境。
#    小的安装包（共 11 MB）随脚本包带来；11 个大的（共约 360 MB）从镜像下载，版本固定。
#    如果上传了 ur5_vla_simwheels_20261128.part* 分卷，就全部离线安装，不联网。
MIRROR=https://pypi.tuna.tsinghua.edu.cn/simple
export UV_HTTP_TIMEOUT=600 UV_CONCURRENT_DOWNLOADS=4
if [ ! -x "$SIMENV/bin/python" ]; then
  "$UV" venv "$SIMENV" --python "$(command -v python3)"
fi
PARTS=""
for d in "$A100_WORK" "$A100_WORK/.." "${A100_PARTS_DIR:-$A100_WORK}"; do
  if ls "$d"/ur5_vla_simwheels_20261128.part* > /dev/null 2>&1; then PARTS="$(cd "$d" && pwd)"; break; fi
done
if [ -n "$PARTS" ]; then
  (cd "$PARTS" && sha256sum -c "$A100_WORK/vendor/simwheels_parts.sha256")
  rm -rf "$A100_WORK/vendor/simwheels"
  cat "$PARTS"/ur5_vla_simwheels_20261128.part* | tar -C "$A100_WORK/vendor" -xf -
  "$UV" pip install --python "$SIMENV/bin/python" --offline --no-index --no-deps "$A100_WORK"/vendor/simwheels/*.whl
else
  rm -rf "$A100_WORK/vendor/simwheels_small"
  tar -C "$A100_WORK/vendor" -xf "$A100_WORK/vendor/simwheels_small.tar"
  "$UV" pip install --python "$SIMENV/bin/python" --offline --no-index --no-deps "$A100_WORK"/vendor/simwheels_small/*.whl
  ok=0
  for idx in "$MIRROR" "https://pypi.org/simple" "$MIRROR" "https://pypi.org/simple"; do
    echo "[sim] 从 $idx 下载大的安装包"
    if "$UV" pip install --python "$SIMENV/bin/python" --no-deps --only-binary :all: --default-index "$idx"          -r "$HERE/sim_big_requirements.txt"; then ok=1; break; fi
  done
  [ "$ok" = 1 ] || { echo "[sim] 大的安装包没有下载成功。可以改为上传 ur5_vla_simwheels_20261128.part00–06 后重跑"; exit 4; }
fi
"$UV" pip freeze --python "$SIMENV/bin/python" > "$A100_WORK/logs/sim_pip_freeze.txt"

# 3. 离屏渲染：依次试几种方式，用零动作跑两步并检查画面不是全黑
probe() {   # $1 = 名字，其余 = 这种方式要设的环境变量
  local name=$1; shift
  rm -rf "$A100_WORK/tmp/probe"
  printf 'export %s\n' "$@" > "$A100_WORK/.stamps/render_env"
  if sim_run "$HERE/libero_eval.py" --suite libero_object --tasks 0 --trials 1 --policy dummy \
       --max-steps 2 --out "$A100_WORK/tmp/probe" > "$A100_WORK/logs/render_probe_$name.log" 2>&1 &&
     sim_run -c "
import sys, numpy as np
from PIL import Image
a = np.asarray(Image.open('$A100_WORK/tmp/probe/frames/libero_object__nominal__task0.png'), float)
print('画面亮度标准差', a.std())
sys.exit(0 if a.std() > 5 else 1)"; then
    echo "[sim] 渲染方式：$name"; echo "$name" > "$A100_WORK/logs/render_backend.txt"; return 0
  fi
  echo "[sim] $name 不可用：$(grep -E "Error|sitecustomize" "$A100_WORK/logs/render_probe_$name.log" | tail -n 2 | cut -c1-300)"
  rm -f "$A100_WORK/.stamps/render_env"; return 1
}
unset CUDA_VISIBLE_DEVICES || true
probe egl_gpu0 MUJOCO_GL=egl PYOPENGL_PLATFORM=egl MUJOCO_EGL_DEVICE_ID=0 ||
probe egl_gpu1 MUJOCO_GL=egl PYOPENGL_PLATFORM=egl MUJOCO_EGL_DEVICE_ID=1 ||
probe egl_soft MUJOCO_GL=egl PYOPENGL_PLATFORM=egl EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 ||
probe osmesa MUJOCO_GL=osmesa PYOPENGL_PLATFORM=osmesa || {
  # 系统里没有可用的图形库：在包目录里单独放一份 Mesa（新建一个 conda 目录，不动 base 环境）
  echo "[sim] 系统自带的渲染方式都不可用，下载一份软件渲染库到包目录"
  CH=https://mirrors.tuna.tsinghua.edu.cn/anaconda/cloud/conda-forge
  [ -d "$A100_WORK/mesa/lib" ] || conda create -y -q -p "$A100_WORK/mesa" --override-channels -c "$CH" "mesalib<25" ||
    conda create -y -q -p "$A100_WORK/mesa" --override-channels -c conda-forge "mesalib<25" || true
  probe osmesa_private MUJOCO_GL=osmesa PYOPENGL_PLATFORM=osmesa "LD_LIBRARY_PATH=$A100_WORK/mesa/lib" "A100_MESA_LIB=$A100_WORK/mesa/lib" || {
    echo "[sim] 没有找到能用的离屏渲染方式"; exit 5; }
}
touch "$A100_WORK/.stamps/sim_ok"
echo "SIM_OK"
