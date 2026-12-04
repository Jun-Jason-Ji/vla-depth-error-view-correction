"""启动 openpi 的策略服务（scripts/serve_policy.py），参数原样传过去。在 openpi 目录下运行。

多包这一层的原因：在这台机器上，serve_policy.py 自己的加载顺序（先 openpi.policies.policy，
后 lerobot）会让进程段错误退出；先加载 lerobot 就没事（2026-11-28 逐个试出来的）。
"""
import runpy
import sys

import lerobot.common.datasets.lerobot_dataset  # noqa: F401  必须在 openpi.policies 之前

sys.argv[0] = "scripts/serve_policy.py"
runpy.run_path("scripts/serve_policy.py", run_name="__main__")
