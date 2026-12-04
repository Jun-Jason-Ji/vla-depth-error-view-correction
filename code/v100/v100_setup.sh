#!/usr/bin/env bash
# 装第七轮在 V100 上要的环境，都在包目录里。每一步成功后写标记，再跑时跳过。
#   1. Python 3.11（随包带的独立版本；机器自带的是 3.12，OFT 要的 tensorflow 2.15 不支持）
#   2. 仿真环境 simenv：随包的安装包，离线装
#   3. LIBERO 源码和场景（初始状态已转成 .npy）
#   4. 离屏渲染检查：CPU 软件渲染，零动作跑两步，画面不能是全黑
#   5. OFT 环境 oftenv：随包的安装包离线装；torch 2.7.1（带 V100 要的 sm_70）和 CUDA 库从清华镜像下载
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
source "$HERE/sim_env.sh"
cd "$A100_WORK"
S="$A100_WORK/.stamps"
V="$BUNDLE/vendor"
[ -f "$S/setup_ok" ] && { echo "[setup] 已装好，跳过"; exit 0; }

# 1. Python
if [ ! -f "$S/python_ok" ]; then
  rm -rf "$A100_WORK/python" && mkdir -p "$A100_WORK/python"
  tar -C "$A100_WORK/python" --strip-components=1 -xzf "$V/python311.tar.gz"
  "$PY311" -c "import sys, ssl, sqlite3, ensurepip; print('[setup] Python', sys.version.split()[0])"
  touch "$S/python_ok"
fi

# 2. 仿真环境
if [ ! -f "$S/simenv_ok" ]; then
  rm -rf "$SIMENV"
  "$PY311" -m venv "$SIMENV"
  "$SIMENV/bin/pip" install -q --no-index --no-deps "$V"/simwheels/*.whl
  "$SIMENV/bin/pip" freeze > "$A100_WORK/logs/sim_pip_freeze.txt"
  touch "$S/simenv_ok"
fi

# 3. LIBERO
if [ ! -f "$S/libero_ok" ]; then
  rm -rf "$LIBERO_ROOT"
  tar -C "$A100_WORK" -xzf "$V/libero.tar.gz"
  L="$LIBERO_ROOT/libero/libero"
  printf 'benchmark_root: %s\nbddl_files: %s\ninit_states: %s\nassets: %s\ndatasets: %s\n' \
    "$L" "$L/bddl_files" "$L/init_files" "$L/assets" "$A100_WORK/tmp" > "$LIBERO_CONFIG_PATH/config.yaml"
  n=$(find "$L/init_files" -name '*.pruned_init.npy' | wc -l)
  [ "$n" -ge 40 ] || { echo "[setup] LIBERO 的初始状态 .npy 只有 $n 个"; exit 3; }
  touch "$S/libero_ok"
fi

# 4. 离屏渲染
if [ ! -f "$S/render_ok" ]; then
  [ -f "$MESA_VENDOR" ] || { echo "[setup] 找不到 Mesa 的 EGL 配置 $MESA_VENDOR（系统没有装 libegl-mesa0？）"; exit 4; }
  rm -rf "$A100_WORK/tmp/probe"
  if sim_run "$HERE/libero_eval.py" --suite libero_object --tasks 0 --trials 1 --policy dummy --max-steps 2 \
       --out "$A100_WORK/tmp/probe" > "$A100_WORK/logs/render_probe.log" 2>&1 &&
     sim_run -c "
import sys, numpy as np
from PIL import Image
a = np.asarray(Image.open('$A100_WORK/tmp/probe/frames/libero_object__nominal__task0.png'), float)
print('[setup] 渲染画面亮度标准差', round(a.std(), 1))
sys.exit(0 if a.std() > 5 else 1)"; then
    touch "$S/render_ok"
  else
    echo "[setup] 软件渲染不可用，最后几行："; tail -n 15 "$A100_WORK/logs/render_probe.log"; exit 4
  fi
fi

# 5. OFT 环境
if [ ! -f "$S/oftenv_ok" ]; then
  rm -rf "$OFTENV"
  "$PY311" -m venv "$OFTENV"
  "$OFTENV/bin/pip" install -q --no-index --no-deps "$V"/oftwheels/*.whl
  if [ -n "${V100_TORCH_LOCAL:-}" ]; then          # 只在本机测试时用：本机的显卡要 cu128 版
    "$OFTENV/bin/pip" install -q --no-index --no-deps "$V100_TORCH_LOCAL"/*.whl
  else
    ok=0
    for try in 1 2 3; do                             # 其余依赖都已装好，这里只会下 torch、torchvision、CUDA 库和 triton
      if "$OFTENV/bin/pip" install --progress-bar off --timeout 120 torch==2.7.1 torchvision==0.22.1; then ok=1; break; fi
      echo "[setup] 第 $try 次从 $PIP_INDEX_URL 安装 torch 没有成功，重试"
    done
    [ "$ok" = 1 ] || { echo "[setup] torch 没有装上"; exit 5; }
  fi
  "$OFTENV/bin/pip" freeze > "$A100_WORK/logs/oft_pip_freeze.txt"
  CUDA_VISIBLE_DEVICES="${V100_CARDS%%,*}" "$OFTENV/bin/python" - <<'PY'
import os
import torch, torchvision, transformers, tensorflow as tf, timm, tokenizers
for m in (torch, torchvision, transformers, tf, timm, tokenizers):
    print("[setup]", m.__name__, m.__version__)
assert transformers.__version__.startswith("4.40"), transformers.__version__
assert torch.cuda.is_available(), "torch 看不到显卡"
cap = torch.cuda.get_device_capability(0)
arch = f"sm_{cap[0]}{cap[1]}"
print("[setup] 显卡", torch.cuda.get_device_name(0), arch, "torch 支持", torch.cuda.get_arch_list())
assert arch in torch.cuda.get_arch_list() or os.environ.get("V100_LOCAL_TEST"), f"这个 torch 不支持 {arch}"
PY
  touch "$S/oftenv_ok"
fi
touch "$S/setup_ok"
echo "SETUP_OK"
