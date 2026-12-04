#!/usr/bin/env bash
# 看进度：当前状态、评测汇总（或显存试跑结果）、最新日志的最后几行。
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
cat "$A100_WORK/STATUS.json" 2>/dev/null || echo "还没有状态文件"
if ls "$A100_WORK"/results/eval/*.jsonl > /dev/null 2>&1; then
  python3 "$HERE/aggregate.py" "$A100_WORK/results/eval"
elif [ -f "$A100_WORK/results/memtest.jsonl" ]; then
  cat "$A100_WORK/results/memtest.jsonl"
fi
last="$(ls -t "$A100_WORK"/logs/run_*.log 2>/dev/null | head -n1)"
[ -n "$last" ] && tail -n 8 "$last"
