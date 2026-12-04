#!/usr/bin/env bash
# OpenVLA-OFT 的环境：离线装好，不联网。成功后写 .stamps/oft_ok，再次运行直接跳过。
#   - 安装包都在 vendor/oftwheels（transformers 用 OFT 自己的 4.40.1 分支、tensorflow-cpu 2.15 等）；
#   - torch 不另装：借用 openpi 环境里已有的 torch 2.7.1（加一个 .pth，排在 oftenv 自己的包后面）；
#   - 仓库源码 vendor/openvla-oft（提交 e4287e94），权重 models/openvla-7b-oft-finetuned-libero-spatial-object-goal-10。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
cd "$A100_WORK"
if [ -f .stamps/oft_ok ]; then echo "[oft] 已装好，跳过"; exit 0; fi
V="$A100_WORK/oftenv"
OPY="$OPENPI_DIR/.venv/bin/python"
[ -x "$OPY" ] || { echo "[oft] 找不到 openpi 环境 $OPY"; exit 2; }
"$OPY" -c "import sys; assert sys.version_info[:2] == (3, 11), sys.version" || { echo "[oft] openpi 环境不是 Python 3.11"; exit 2; }
[ -d vendor/oftwheels ] && [ -d vendor/openvla-oft/prismatic ] \
  || { echo "[oft] 包里的 vendor/oftwheels 或 vendor/openvla-oft 不完整"; exit 2; }

# 权重：从 ModelScope 的转存下载，逐个文件用 Hugging Face 官方版本的 SHA256 核对（oft_weights.sha256，
# 官方提交 638918f3），对不上就删掉重下，三次都不对就停。已经核对过的文件不重下。
M="$A100_WORK/models/openvla-7b-oft-finetuned-libero-spatial-object-goal-10"
URL="${OFT_WEIGHTS_URL:-https://www.modelscope.cn/models/a11111ad/openvla-7b-oft-finetuned-libero-spatial-object-goal-10/resolve/master}"
mkdir -p "$M" "$A100_WORK/.stamps/oftw"
need_kb=$(awk '{s += $2} END {print int(s / 1024) + 3 * 1024 * 1024}' "$HERE/oft_weights.sha256")   # 权重 + 3 GB 余量
have_kb=$(( $(du -sk "$M" | cut -f1) + $(df -Pk "$M" | awk 'NR == 2 {print $4}') ))
[ "$have_kb" -ge "$need_kb" ] || { echo "[oft] 磁盘不够：$(df -Ph "$M" | awk 'NR == 2 {print $6}') 剩 $((have_kb / 1048576)) GB，需要约 $((need_kb / 1048576)) GB"; exit 4; }
while read -r sum size name; do
  [ -n "$name" ] || continue
  [ -f "$A100_WORK/.stamps/oftw/$name.ok" ] && [ -f "$M/$name" ] && continue
  ok=0
  for try in 1 2 3; do
    set_status SETUP "下载 OpenVLA-OFT 权重：$name（$((size / 1048576)) MiB，第 $try 次）"
    echo "[oft] 下载 $name（$((size / 1048576)) MiB）"
    for _ in $(seq 30); do       # 断了就从断点接着下（这台机器的 curl 7.64 没有 --retry-all-errors）
      [ "$(stat -c %s "$M/$name" 2>/dev/null || echo 0)" -ge "$size" ] && break
      curl -sSL --retry 5 --retry-delay 10 --connect-timeout 30 -C - -o "$M/$name" "$URL/$name" || sleep 10
    done
    if [ "$(stat -c %s "$M/$name" 2>/dev/null || echo 0)" = "$size" ] && echo "$sum  $M/$name" | sha256sum -c --quiet -; then
      ok=1; touch "$A100_WORK/.stamps/oftw/$name.ok"; break
    fi
    echo "[oft] $name 大小或校验值不对，删掉重下"; rm -f "$M/$name"
  done
  [ "$ok" = 1 ] || { echo "[oft] $name 三次都没有下对，停止"; exit 3; }
done < "$HERE/oft_weights.sha256"
echo "[oft] 权重 $(wc -l < "$HERE/oft_weights.sha256") 个文件都和官方版本一致"

rm -rf "$V"
"$OPY" -m venv --without-pip "$V"
"$UV" pip install --python "$V/bin/python" --offline --no-index --no-deps vendor/oftwheels/*.whl
SP="$("$V/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
TORCH_SP="$("$OPY" -c 'import os, torch; print(os.path.dirname(os.path.dirname(torch.__file__)))')"
echo "$TORCH_SP" > "$SP/zz_openpi_torch.pth"
echo "[oft] torch 借自 $TORCH_SP"
"$UV" pip freeze --python "$V/bin/python" > "$A100_WORK/logs/oft_pip_freeze.txt" || true

# 检查：版本对、来源对、看得到显卡（只建立连接）
"$V/bin/python" - <<'PY'
import os, sys
import torch, torchvision                      # 都借自 openpi 环境（timm 要用 torchvision）
import transformers, tensorflow as tf, timm, tokenizers
for m in (torch, torchvision, transformers, tf, timm, tokenizers):
    print("[oft]", m.__name__, m.__version__, os.path.dirname(m.__file__))
assert transformers.__version__.startswith("4.40"), transformers.__version__
assert "/oftenv/" in transformers.__file__ and "/oftenv/" in tf.__file__
assert torch.cuda.is_available(), "torch 看不到显卡"
print("[oft] 显卡", torch.cuda.get_device_name(0))
PY
touch .stamps/oft_ok
echo "OFT_SETUP_OK"
