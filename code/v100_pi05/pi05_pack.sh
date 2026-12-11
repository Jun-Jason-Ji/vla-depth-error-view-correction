#!/usr/bin/env bash
# 把要带回本机的东西打成一个包：日志、评测记录、状态。不含权重和环境。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
cd "$A100_WORK"
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT="$A100_WORK/ur5_vla_results_v100pi05_${STAMP}.tar.gz"
nvidia-smi -i "$V100_CARDS" > logs/nvidia_smi_at_pack.txt 2>&1 || true
items=(logs results)
[ -f STATUS.json ] && items+=(STATUS.json)
tar -czf "$OUT.part" "${items[@]}"
mv "$OUT.part" "$OUT"
sha256sum "$(basename "$OUT")" > "$OUT.sha256"
echo "[pack] $OUT ($(du -h "$OUT" | cut -f1))"
