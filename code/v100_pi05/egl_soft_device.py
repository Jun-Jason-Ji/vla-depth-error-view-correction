"""打印 Mesa 软件渲染设备在 EGL 设备列表里的编号（给 MUJOCO_EGL_DEVICE_ID 用）。
robosuite 默认拿 CUDA_VISIBLE_DEVICES 的卡号当 EGL 设备编号，在多卡服务器上会落到 /dev/dri 的显卡节点，
普通用户打不开，也不能强制软件渲染。这里按扩展名 EGL_MESA_device_software 找软件设备。找不到时退出码 1。
设备列表和 robosuite 用的是同一个函数（mujoco.egl.egl_ext.eglQueryDevicesEXT），编号一致。"""
import ctypes
import os
import sys

os.environ.setdefault("PYOPENGL_PLATFORM", "egl")
from mujoco.egl import egl_ext as EGL  # noqa: E402

_query = ctypes.CFUNCTYPE(ctypes.c_char_p, EGL.EGLDeviceEXT, EGL.EGLint)(
    EGL.eglGetProcAddress("eglQueryDeviceStringEXT"))

devices = EGL.eglQueryDevicesEXT()
for i, dev in enumerate(devices):
    ext = (_query(dev, EGL.EGL_EXTENSIONS) or b"").decode(errors="replace").strip()
    print(f"[egl] 设备 {i}: {ext or '(无扩展)'}", file=sys.stderr)
    if "EGL_MESA_device_software" in ext:
        print(i)
        sys.exit(0)
print(f"[egl] {len(devices)} 个 EGL 设备里没有 Mesa 软件设备", file=sys.stderr)
sys.exit(1)
