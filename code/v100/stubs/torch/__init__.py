"""占位模块。LIBERO 的任务表在导入时写了 import torch，但仿真本身不用它；
初始状态已经在本机转成 .npy，评测脚本直接读 .npy。只放在仿真进程的搜索路径里。"""


def load(*args, **kwargs):
    raise RuntimeError("仿真环境里没有装 torch；初始状态请读同名的 .npy 文件")
