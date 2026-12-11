# 仿真进程的环境。先 source env.sh 再 source 这个文件。
# 画面一律用 CPU 软件渲染（Mesa 的 EGL，强制不用 NVIDIA 的 EGL）：EGL 的设备编号和 CUDA 的卡号对不上，
# 用显卡渲染可能落到别人的卡上。仿真进程本身不用 CUDA，CUDA_VISIBLE_DEVICES 显式设为空。
MESA_VENDOR="${V100_MESA_VENDOR:-/usr/share/glvnd/egl_vendor.d/50_mesa.json}"

sim_run() {
  (
    export PYTHONPATH="$BUNDLE/v100/stubs:$LIBERO_ROOT:$OPENPI_CLIENT"
    export PYTHONNOUSERSITE=1 PYNPUT_BACKEND=dummy MPLBACKEND=Agg
    export NUMBA_CACHE_DIR="$A100_WORK/cache/numba" MPLCONFIGDIR="$A100_WORK/cache/mpl"
    export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
    export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1
    export __EGL_VENDOR_LIBRARY_FILENAMES="$MESA_VENDOR"
    # 仿真进程不用 CUDA：显式设成空，一张卡都看不到（比固定 5 号卡更严）。
    # robosuite 默认把 CUDA_VISIBLE_DEVICES 当 EGL 设备编号（会落到 /dev/dri 的显卡节点，普通用户打不开），
    # 而且它非空时要求 MUJOCO_EGL_DEVICE_ID 是其中一个卡号；设成空后改用 MUJOCO_EGL_DEVICE_ID 指定
    # Mesa 软件设备的编号，第一次查出来后存在 .stamps/egl_soft_device
    export CUDA_VISIBLE_DEVICES=
    local f="$A100_WORK/.stamps/egl_soft_device"
    if [ ! -s "$f" ]; then
      "$SIMENV/bin/python" "$BUNDLE/v100/egl_soft_device.py" > "$f.tmp" && mv "$f.tmp" "$f" ||
        { rm -f "$f.tmp"; echo "[sim] 找不到 Mesa 软件渲染设备" >&2; exit 4; }
    fi
    export MUJOCO_EGL_DEVICE_ID="$(cat "$f")"
    exec "$SIMENV/bin/python" "$@"
  )
}
