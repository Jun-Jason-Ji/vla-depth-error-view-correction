#!/usr/bin/env bash
# 在仿真环境里运行一条 python 命令（给 pool.py 用）：bash sim_py.sh libero_eval.py --suite ...
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
source "$HERE/sim_env.sh"
export LP_NUM_THREADS="${V100_LP_THREADS:-1}"     # 软件渲染每个进程一个线程
sim_run "$@"
