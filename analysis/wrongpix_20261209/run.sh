#!/usr/bin/env bash
# bash run.sh [parallel jobs] [jobs file]   (inside WSL)
P=/mnt/e/research/the_world/world_model_pilot_2026-11-22
S=$P/local_sim; L=$S/LIBERO-8f1084e3132a39270c3a13ebe37270a43ece2a01
V="$P/UR5真机实验包/code/v100_pi05/ur5_vla_v100_pi05/v100"
H=$P/vla_analysis/wrongpix_20261209
T=$H/work; mkdir -p $T/cfg $H/out $H/logs
printf 'benchmark_root: %s\nbddl_files: %s\ninit_states: %s\nassets: %s\ndatasets: %s\n' $L/libero/libero $L/libero/libero/bddl_files $L/libero/libero/init_files $L/libero/libero/assets $T > $T/cfg/config.yaml
export LIBERO_CONFIG_PATH=$T/cfg PYTHONPATH=$L MUJOCO_GL=egl PYOPENGL_PLATFORM=egl EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 PYNPUT_BACKEND=dummy MPLBACKEND=Agg NUMBA_CACHE_DIR=$T/numba MPLCONFIGDIR=$T/mpl OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 LP_NUM_THREADS=2
export S V H
one() {
  set -- $1; s=$1; c=$2; m=$3
  [ -f "$H/logs/$s.$c.$m.done" ] && return 0
  cd $H/work && $S/venv/bin/python $H/wrongpix.py "$V" --suite $s --camera "$c" --mode "$m" --policy dummy --trials 1 --tasks ${TASKS:-0,3,6,9} \
     --max-steps ${STEPS:-60} --tag wp --out $H/out > "$H/logs/$s.$c.$m.log" 2>&1 && touch "$H/logs/$s.$c.$m.done"
}
export -f one
cat ${2:-$H/jobs.txt} | xargs -P ${1:-6} -I{} bash -c 'one "{}"'
echo ALL_DONE $(ls $H/logs/*.done 2>/dev/null | wc -l) / $(wc -l < ${2:-$H/jobs.txt})
