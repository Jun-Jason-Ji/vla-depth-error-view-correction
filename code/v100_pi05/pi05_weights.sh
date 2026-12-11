#!/usr/bin/env bash
# π0.5 的 LIBERO 权重（pi05_libero，16 个文件，约 11.6 GB）：从官方公开桶用 https 直接下载，断了接着下。
# 这里只核对每个文件的大小；内容的校验（CRC32C，官方桶给出的值）等 Python 环境装好后由 pi05_check.py 做。
# 成功写 .stamps/weights_dl_ok，失败写 .stamps/weights_failed（pi05_setup.sh 等这两个文件）。
#   PI05_WEIGHTS_URL=…   换一个下载地址（目录结构要和官方桶一样）
# 这台机器连不上官方桶时：把 A100 上的
#   /home/project/ur5_vla_bundle_20261127/cache/openpi/openpi-assets/checkpoints/pi05_libero
# 或本机的 local_sim/models/pi05_libero 整个目录拷到 $PI05_CKPT，再重跑同一条命令（已有且大小对的文件不重下）。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
S="$A100_WORK/.stamps"
rm -f "$S/weights_failed"
[ -f "$S/weights_dl_ok" ] && { echo "[weights] 已下好"; exit 0; }
URL="${PI05_WEIGHTS_URL:-https://storage.googleapis.com/openpi-assets/checkpoints/pi05_libero}"
LIST="$HERE/pi05_weights.crc32c"
M="$PI05_CKPT"
mkdir -p "$M"
fail() { echo "[weights] $*"; echo "$*" > "$S/weights_failed"; exit 3; }
size_of() { stat -c %s "$1" 2>/dev/null || echo 0; }
missing() { while read -r _ size name; do [ -n "$name" ] && [ "$(size_of "$M/$name")" != "$size" ] && echo "$size $name"; done < "$LIST"; }

if [ -n "$(missing)" ]; then
  # 先用一个 2 KB 的小文件试一下能不能连上
  probe="assets/physical-intelligence/libero/norm_stats.json"
  mkdir -p "$M/$(dirname "$probe")"
  if ! curl -sSL --connect-timeout 20 -m 60 -o "$M/$probe" "$URL/$probe"; then
    fail "连不上权重的下载地址 $URL。请把 pi05_libero 目录（16 个文件，11.6 GB）拷到 $M 后重跑同一条命令"
  fi
fi

get() {    # 大小 文件名
  local size=$1 name=$2 try
  mkdir -p "$M/$(dirname "$name")"
  [ "$(size_of "$M/$name")" -gt "$size" ] && rm -f "$M/$name"
  for try in $(seq 80); do
    [ "$(size_of "$M/$name")" = "$size" ] && return 0
    curl -sSL --retry 5 --retry-delay 10 --connect-timeout 30 -C - -o "$M/$name" "$URL/$name" || sleep 10
    [ "$(size_of "$M/$name")" -gt "$size" ] && rm -f "$M/$name"
  done
  return 1
}
echo "[weights] $(date '+%T') 开始下载到 $M"
while read -r size name; do
  # 同时下 3 个文件
  while [ "$(jobs -rp | wc -l)" -ge 3 ]; do sleep 2; done
  ( get "$size" "$name" && echo "[weights] $(date '+%T') 好了 $name（$((size / 1048576)) MiB）" \
      || echo "[weights] $(date '+%T') 没下完 $name" ) &
done < <(missing)
wait
left="$(missing)"
[ -z "$left" ] || fail "有文件没有下完：$(echo "$left" | awk '{print $2}' | tr '\n' ' ')；重跑同一条命令接着下"
touch "$S/weights_dl_ok"
echo "[weights] $(date '+%T') 16 个文件的大小都对，$(du -sh "$M" | cut -f1)"
