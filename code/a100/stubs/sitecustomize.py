"""仿真进程启动时自动执行。容器里没有系统图形库，软件渲染库 OSMesa 放在包目录里
（环境变量 A100_MESA_LIB 指向它）。PyOpenGL 按文件名加载 libOSMesa.so，失败时不报原因；
这里先按完整路径把库加载进进程，之后 PyOpenGL 按名字再找时会直接用已加载的这一份。
加载不成功时把真正的原因打印出来。"""
import os
import sys

_dir = os.environ.get("A100_MESA_LIB")
if _dir:
    import ctypes
    try:
        ctypes.CDLL(os.path.join(_dir, "libOSMesa.so.8"), ctypes.RTLD_GLOBAL)
    except OSError as exc:
        print(f"[sitecustomize] 加载 {_dir}/libOSMesa.so.8 失败：{exc}；"
              f"LD_LIBRARY_PATH={os.environ.get('LD_LIBRARY_PATH')}", file=sys.stderr)
