#!/usr/bin/env bash
# 把要带回本机的东西打成一个包：日志、试跑结果、状态。不含权重、环境和缓存。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
cd "$A100_WORK"
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT="$A100_WORK/ur5_vla_results_${STAMP}.tar.gz"
nvidia-smi > logs/nvidia_smi_at_pack.txt 2>&1 || true
items=(logs results)
[ -f STATUS.json ] && items+=(STATUS.json)
tar -czf "$OUT.part" --exclude='*.mem' "${items[@]}"
mv "$OUT.part" "$OUT"
sha256sum "$(basename "$OUT")" > "$OUT.sha256"
sync
echo "[pack] $OUT ($(du -h "$OUT" | cut -f1))"
