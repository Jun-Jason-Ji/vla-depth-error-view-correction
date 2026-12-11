#!/usr/bin/env bash
# 在 V100 上搭 π0.5（openpi，提交 215abfb2，和 A100 上同一份锁定的依赖版本）。每一步成功后写标记，重跑时跳过。
#   0. 检查：旁边的 OFT 包（Python 3.11、仿真环境）在不在，磁盘够不够
#   1. 权重在后台下载（约 11.6 GB，官方公开桶，https）
#   2. Python 环境 pi05env：锁定版本的安装包从清华镜像下载（约 6 GB），lerobot / dlimp 用随包带的
#   3. openpi 源码、分词器文件（随包带）
#   4. 检查：能导入，jax 能看到显卡
#   5. 等权重下完，逐个文件核对 CRC32C
#   6. 真模型测试：挑空闲显存最多的一张卡加载 π0.5，单个 / 批量推理对比，量速度和显存
#      （显存上限设为 PI05_TEST_MIB，默认 12000 MiB，不会挤占同一张卡上正在跑的评测）
# 第 1–5 步只用 CPU、磁盘、网络。
#   PI05_TEST_MIB=12000   真模型测试最多用多少显存；没有一张卡空出这么多就跳过第 6 步（不算失败）
#   PI05_SKIP_TEST=1      不做第 6 步
#   PI05_WHEELS=<目录>    依赖从这个目录离线安装（镜像都连不上时的备用路线）
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
cd "$A100_WORK"
S="$A100_WORK/.stamps"
V="$BUNDLE/vendor"
say() { echo "[setup $(date '+%F %T')] $*"; }
fail() { set_status "$1" "$2"; say "$2"; exit 1; }

# ---- 0. 检查 ----
[ -x "$PY311" ] || fail FAILED_SETUP "找不到 Python 3.11：$PY311。这个包要解在已经装好的 ur5_vla_v100_r7 旁边（同一个上级目录）"
"$PY311" -c "import sys, ssl, venv; assert sys.version_info[:2] == (3, 11)" || fail FAILED_SETUP "$PY311 不能用"
if [ ! -f "$S/env_ok" ] || [ ! -f "$S/weights_ok" ]; then
  have=$(( $(disk_free_gb) + $(du -sk "$PI05ENV" "$A100_WORK/cache" 2>/dev/null | awk '{s += $1} END {print int(s / 1048576)}') ))
  [ "$have" -ge 30 ] || fail FAILED_SETUP "磁盘不够：$(df -Ph "$A100_WORK" | awk 'NR == 2 {print $6}') 可用约 $have GB，需要约 30 GB（权重 12 + 环境 9 + 下载缓存）"
  say "磁盘可用约 $have GB"
fi

# ---- 1. 权重（后台）----
WPID=""
if [ ! -f "$S/weights_ok" ]; then
  set_status SETUP "下载权重（后台）并安装环境"
  bash "$HERE/pi05_weights.sh" > "$A100_WORK/logs/weights.log" 2>&1 &
  WPID=$!
  say "权重在后台下载（约 11.6 GB），进度：tail $A100_WORK/logs/weights.log"
fi

# ---- 2. Python 环境 ----
UV="$PI05ENV/bin/uv"
if [ ! -f "$S/env_ok" ]; then
  if [ ! -x "$PI05ENV/bin/python" ] || [ ! -x "$PI05ENV/bin/pip" ]; then      # 上次建到一半被打断的也重建
    rm -rf "$PI05ENV"
    "$PY311" -m venv "$PI05ENV" || fail FAILED_SETUP "建不了虚拟环境 $PI05ENV"
  fi
  "$PI05ENV/bin/pip" install -q --no-index --no-deps "$V"/wheels/uv-*.whl || fail FAILED_SETUP "随包带的 uv 装不上"
  "$UV" --version
  # 版本都按锁定清单；镜像连不稳时换一个地址接着装（已下完的包留在缓存里，只补没下完的）
  export UV_CONCURRENT_DOWNLOADS="${UV_CONCURRENT_DOWNLOADS:-6}" UV_HTTP_RETRIES="${UV_HTTP_RETRIES:-8}"
  ok=0
  # 备用：PI05_WHEELS=<目录> 指向已经下好的安装包时，完全离线安装，不连任何镜像
  if [ -n "${PI05_WHEELS:-}" ]; then
    say "从本地目录 $PI05_WHEELS 离线安装依赖"
    "$UV" pip install --python "$PI05ENV/bin/python" --no-deps --no-index --find-links "$PI05_WHEELS" -r "$HERE/pi05_requirements.txt" \
      && { ok=1; echo "$PI05_WHEELS" > "$A100_WORK/logs/pi05_index_used.txt"; } \
      || fail FAILED_SETUP "离线目录 $PI05_WHEELS 里的安装包不全，见上面的输出"
  fi
  [ "$ok" = 1 ] || for idx in "$PI05_INDEX" https://mirrors.aliyun.com/pypi/simple "$PI05_INDEX" https://pypi.org/simple \
             https://mirrors.aliyun.com/pypi/simple "$PI05_INDEX"; do
    say "从 $idx 安装依赖"
    if "$UV" pip install --python "$PI05ENV/bin/python" --no-deps --default-index "$idx" -r "$HERE/pi05_requirements.txt"; then
      ok=1; echo "$idx" > "$A100_WORK/logs/pi05_index_used.txt"; break
    fi
    say "这一次没有装完，换下一个地址接着装"
    sleep 15
  done
  [ "$ok" = 1 ] || fail FAILED_SETUP "依赖没有装完（清华、阿里云镜像和 PyPI 都试过），见上面的输出；重跑同一条命令接着装"
  "$UV" pip install --python "$PI05ENV/bin/python" --no-deps --no-index "$V"/wheels/lerobot-*.whl "$V"/wheels/dlimp-*.whl \
    || fail FAILED_SETUP "随包带的 lerobot / dlimp 装不上"
  # evdev（pynput 在 Linux 上读键盘用的，要现场编译）不在必装清单里：推理服务用不到，装不上不算失败
  if [ -z "${PI05_WHEELS:-}" ]; then
    "$UV" pip install --python "$PI05ENV/bin/python" --no-deps --default-index "$(cat "$A100_WORK/logs/pi05_index_used.txt")" evdev==1.9.2 \
      > "$A100_WORK/logs/evdev_install.log" 2>&1 && say "evdev 也装上了" || say "evdev 没装上（不影响推理服务），原因见 logs/evdev_install.log"
  fi
  touch "$S/env_ok"
fi

# ---- 3. openpi 源码和分词器 ----
if [ ! -f "$S/openpi_ok" ]; then
  rm -rf "$OPENPI_DIR"
  tar -C "$A100_WORK" -xzf "$V"/openpi_src_*.tar.gz || fail FAILED_SETUP "openpi 源码解不开"
  [ -f "$OPENPI_DIR/scripts/serve_policy.py" ] || fail FAILED_SETUP "openpi 源码不完整"
  site="$("$PI05ENV/bin/python" -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")"
  printf '%s\n%s\n' "$OPENPI_DIR/src" "$OPENPI_DIR/packages/openpi-client/src" > "$site/openpi_src.pth"
  mkdir -p "$OPENPI_DATA_HOME/big_vision"
  cp "$V/paligemma_tokenizer.model" "$OPENPI_DATA_HOME/big_vision/paligemma_tokenizer.model"
  echo "8986bb4f423f07f8c7f70d0dbe3526fb2316056c17bae71b1ea975e77a168fc6  $OPENPI_DATA_HOME/big_vision/paligemma_tokenizer.model" \
    | sha256sum -c --quiet - || fail FAILED_SETUP "分词器文件校验不对"
  touch "$S/openpi_ok"
fi
"$UV" pip freeze --python "$PI05ENV/bin/python" > "$A100_WORK/logs/pi05_pip_freeze.txt" 2>/dev/null || true

# ---- 4. 导入检查（只建立连接，占几百 MB 显存，随即释放）----
if [ ! -f "$S/import_ok" ]; then
  read -r card free <<< "$(best_card)"
  say "导入检查用 $card 号卡（空闲 ${free} MiB）"
  if ( cd "$OPENPI_DIR" && CUDA_VISIBLE_DEVICES="$card" "$PI05ENV/bin/python" - <<'PY'
import lerobot.common.datasets.lerobot_dataset  # noqa: F401
import jax, flax, torch, numpy, transformers, openpi, openpi_client, google_crc32c
from openpi.training import config as _config
print("[setup] jax", jax.__version__, "flax", flax.__version__, "torch", torch.__version__, "numpy", numpy.__version__,
      "transformers", transformers.__version__)
devices = jax.devices()
print("[setup] jax 设备", devices)
assert any(d.platform == "gpu" for d in devices), "jax 没有看到显卡"
import jax.numpy as jnp
x = jnp.ones((512, 512), jnp.bfloat16)
print("[setup] 显卡上 bf16 矩阵乘法", float((x @ x).astype(jnp.float32)[0, 0]))
print("[setup] 配置 pi05_libero：", type(_config.get_config("pi05_libero").model).__name__)
PY
  ); then touch "$S/import_ok"; else fail FAILED_SETUP "环境装上了但导入检查没过，见上面的输出"; fi
fi

# ---- 5. 等权重，核对 ----
if [ ! -f "$S/weights_ok" ]; then
  while [ ! -f "$S/weights_dl_ok" ]; do
    [ -f "$S/weights_failed" ] && fail FAILED_WEIGHTS "$(cat "$S/weights_failed")"
    [ -n "$WPID" ] && ! kill -0 "$WPID" 2>/dev/null && [ ! -f "$S/weights_dl_ok" ] && [ ! -f "$S/weights_failed" ] \
      && fail FAILED_WEIGHTS "权重下载进程退出了，见 logs/weights.log"
    set_status SETUP "环境已装好，等权重下载：$(du -sh "$PI05_CKPT" 2>/dev/null | cut -f1) / 11.6G"
    sleep 30
  done
  set_status SETUP "核对权重（CRC32C）"
  if "$PI05ENV/bin/python" "$HERE/pi05_check.py" "$PI05_CKPT" "$HERE/pi05_weights.crc32c"; then
    find "$PI05_CKPT" -exec touch {} +          # openpi 会把修改时间早于 2025-02 的缓存当作过期删掉
    touch "$S/weights_ok"
  else
    rm -f "$S/weights_dl_ok"
    fail FAILED_WEIGHTS "有权重文件和官方的校验值不一致，已删掉坏文件；重跑同一条命令补下"
  fi
fi
say "环境和权重都好了"

# ---- 6. 真模型测试 ----
if [ -n "${PI05_SKIP_TEST:-}" ]; then
  set_status SETUP_OK "环境和权重已装好；真模型测试按要求跳过"; echo SETUP_OK; exit 0
fi
if [ ! -f "$S/modeltest_ok" ]; then
  CAP="${PI05_TEST_MIB:-12000}"
  read -r card free <<< "$(best_card)"
  if [ "${free:-0}" -lt $((CAP + 500)) ]; then
    set_status SETUP_OK_NO_TEST "环境和权重已装好；现在没有一张卡空出 ${CAP} MiB（最多 ${card} 号卡 ${free} MiB），真模型测试没做，卡空了重跑同一条命令"
    say "没有一张卡空出 ${CAP} MiB，真模型测试先不做"; echo SETUP_OK_NO_TEST; exit 0
  fi
  total=$(nvidia-smi -i "$card" --query-gpu=memory.total --format=csv,noheader,nounits | head -n1 | tr -d ' ')
  frac=$(awk -v c="$CAP" -v t="$total" 'BEGIN {printf "%.3f", c / t}')
  set_status MODELTEST "真模型测试：$card 号卡（空闲 ${free} MiB，我们最多用 ${CAP} MiB）"
  say "真模型测试：$card 号卡，空闲 ${free} MiB，显存上限 ${CAP} MiB（占整卡 $frac）"
  TLOG="$A100_WORK/logs/modeltest_$(date +%Y%m%d_%H%M%S).log"
  ( cd "$OPENPI_DIR" && CUDA_VISIBLE_DEVICES="$card" XLA_PYTHON_CLIENT_MEM_FRACTION="$frac" \
      "$PI05ENV/bin/python" -X faulthandler "$HERE/pi05_modeltest.py" --batches "${PI05_TEST_BATCHES:-1,8}" ) > "$TLOG" 2>&1
  rc=$?
  grep -h "\[modeltest\]\|BATCH_SELFTEST\|PI05_MODELTEST" "$TLOG"
  if [ "$rc" = 0 ] && grep -q "PI05_MODELTEST OK" "$TLOG"; then
    touch "$S/modeltest_ok"
  else
    tail -n 25 "$TLOG" | cut -c1-300
    fail FAILED_MODELTEST "π0.5 在 $card 号卡上没跑通（退出码 $rc）：$(grep -h 'PI05_MODELTEST' "$TLOG" | tail -n1 | cut -c1-200 | tr -d '"')；日志 $TLOG"
  fi
fi
set_status SETUP_OK "π0.5 在 V100 上跑通：$(grep -h 'PI05_MODELTEST OK' "$A100_WORK"/logs/modeltest_*.log | tail -n1 | cut -c18- | tr -d '"')"
echo SETUP_OK
