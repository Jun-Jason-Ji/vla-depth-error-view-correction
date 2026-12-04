#!/usr/bin/env bash
# 在仿真环境里运行一条 python 命令（给 pool.py 用）：bash sim_py.sh libero_eval.py --suite ...
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
source "$HERE/sim_env.sh"
# 软件渲染默认会按核数开很多线程；并发跑很多个进程时每个进程只给一个渲染线程
export LP_NUM_THREADS="${A100_LP_THREADS:-1}"
sim_run "$@"
