#!/usr/bin/env bash
# OpenVLA-OFT 权重：从 ModelScope 的转存下载，逐个文件用 Hugging Face 官方版本的 SHA256 核对
# （oft_weights.sha256，官方提交 638918f3）。对不上就删掉重下，三次都不对就停。已核对过的不重下。
# 成功写 .stamps/weights_ok，失败写 .stamps/weights_failed（v100_run.sh 等这两个文件）。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
rm -f "$A100_WORK/.stamps/weights_failed"
[ -f "$A100_WORK/.stamps/weights_ok" ] && { echo "[weights] 已下好"; exit 0; }
M="$OFT_CKPT"
URL="${OFT_WEIGHTS_URL:-https://www.modelscope.cn/models/a11111ad/openvla-7b-oft-finetuned-libero-spatial-object-goal-10/resolve/master}"
mkdir -p "$M" "$A100_WORK/.stamps/oftw"
fail() { echo "[weights] $*"; touch "$A100_WORK/.stamps/weights_failed"; exit 3; }
while read -r sum size name; do
  [ -n "$name" ] || continue
  [ -f "$A100_WORK/.stamps/oftw/$name.ok" ] && [ -f "$M/$name" ] && continue
  ok=0
  for try in 1 2 3; do
    echo "[weights] $(date '+%T') 下载 $name（$((size / 1048576)) MiB，第 $try 次）"
    for _ in $(seq 60); do       # 断了就从断点接着下
      [ "$(stat -c %s "$M/$name" 2>/dev/null || echo 0)" -ge "$size" ] && break
      curl -sSL --retry 5 --retry-delay 10 --connect-timeout 30 -C - -o "$M/$name" "$URL/$name" || sleep 10
    done
    if [ "$(stat -c %s "$M/$name" 2>/dev/null || echo 0)" = "$size" ] && echo "$sum  $M/$name" | sha256sum -c --quiet -; then
      ok=1; touch "$A100_WORK/.stamps/oftw/$name.ok"; break
    fi
    echo "[weights] $name 大小或校验值不对，删掉重下"; rm -f "$M/$name"
  done
  [ "$ok" = 1 ] || fail "$name 三次都没有下对，停止"
done < "$HERE/oft_weights.sha256"
touch "$A100_WORK/.stamps/weights_ok"
echo "[weights] $(date '+%T') 权重 $(wc -l < "$HERE/oft_weights.sha256") 个文件都和官方版本一致"
