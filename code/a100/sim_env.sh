# 仿真进程的环境。先 source env.sh 再 source 这个文件。
# 仿真用单独的小环境 simenv（不动 openpi 的环境），LIBERO 源码和资源在 vendor/LIBERO。
export SIMENV="$A100_WORK/simenv"
export LIBERO_ROOT="$A100_WORK/vendor/LIBERO"
export LIBERO_CONFIG_PATH="$A100_WORK/config/libero"
export EVAL_DIR="$A100_WORK/results/eval"
mkdir -p "$LIBERO_CONFIG_PATH" "$EVAL_DIR" "$A100_WORK/logs/eval" "$A100_WORK/cache/numba" "$A100_WORK/cache/mpl"

# sim_run <python 参数...>：在仿真环境里运行。搜索路径只对这一条命令生效。
sim_run() {
  (
    [ -f "$A100_WORK/.stamps/render_env" ] && source "$A100_WORK/.stamps/render_env"
    export PYTHONPATH="$BUNDLE/a100/stubs:$LIBERO_ROOT:$OPENPI_DIR/packages/openpi-client/src"
    export PYTHONNOUSERSITE=1 PYNPUT_BACKEND=dummy MPLBACKEND=Agg
    export NUMBA_CACHE_DIR="$A100_WORK/cache/numba" MPLCONFIGDIR="$A100_WORK/cache/mpl"
    export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
    exec "$SIMENV/bin/python" "$@"
  )
}
