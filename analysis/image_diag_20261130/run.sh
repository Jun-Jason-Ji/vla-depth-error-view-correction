#!/usr/bin/env bash
# 第六轮第 1 步：本机算校正画面和真训练视角画面的差别
S=local_sim
L=$S/LIBERO-8f1084e3132a39270c3a13ebe37270a43ece2a01
B="UR5真机实验包/code/a100_openpi/ur5_vla_bundle_20261127"
D=<scratch>/r6diag
T=/tmp/r6diag; rm -rf $T; mkdir -p $T/cfg
printf 'benchmark_root: %s\nbddl_files: %s\ninit_states: %s\nassets: %s\ndatasets: %s\n' $L/libero/libero $L/libero/libero/bddl_files $L/libero/libero/init_files $L/libero/libero/assets $T > $T/cfg/config.yaml
export LIBERO_CONFIG_PATH=$T/cfg PYTHONPATH=$L MUJOCO_GL=egl PYOPENGL_PLATFORM=egl EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 PYNPUT_BACKEND=dummy MPLBACKEND=Agg NUMBA_CACHE_DIR=$T/numba MPLCONFIGDIR=$T/mpl
cd $T
$S/venv/bin/python "$D/diag.py" "$B/a100" "$D/out" "${1:-0,3,6,9}" 2>&1 | grep -v -i warning
