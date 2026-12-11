"""在 V100 上真的把 π0.5 跑起来：加载权重 -> 单个推理和批量推理对比 -> 量几档批大小的前向时间和显存。
在 openpi 目录下、用 pi05env 的 Python 运行，CUDA_VISIBLE_DEVICES 由调用方设成一张卡。

    python pi05_modeltest.py [--batches 1,8,16]

通过时最后一行是 PI05_MODELTEST OK …；不通过时是 PI05_MODELTEST FAIL … 且退出码 1。
"""
import argparse
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ap = argparse.ArgumentParser()
ap.add_argument("--batches", default="1,8,16")
ap.add_argument("--dir", default="gs://openpi-assets/checkpoints/pi05_libero")
a = ap.parse_args()


def gpu_mib():
    """这个进程在显卡上占的显存（MiB）；查不到返回 -1。"""
    try:
        out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=30).stdout
        for line in out.splitlines():
            pid, mem = [x.strip() for x in line.split(",")]
            if int(pid) == os.getpid():
                return int(mem)
    except Exception:
        pass
    return -1


try:
    t0 = time.monotonic()
    import numpy as np
    import lerobot.common.datasets.lerobot_dataset  # noqa: F401  和 A100 上一样，先于 openpi.policies 导入
    import jax
    from openpi.policies import policy_config
    from openpi.training import config as _config
    import serve_batch

    devices = jax.devices()
    print(f"[modeltest] jax {jax.__version__} 设备 {devices}，卡 {os.environ.get('CUDA_VISIBLE_DEVICES')}", flush=True)
    assert any(d.platform == "gpu" for d in devices), "jax 没有看到显卡"
    policy = policy_config.create_trained_policy(_config.get_config("pi05_libero"), a.dir)
    print(f"[modeltest] 权重加载用了 {time.monotonic() - t0:.0f} 秒，显存 {gpu_mib()} MiB", flush=True)
    batcher = serve_batch.Batcher(policy, 64)
    ok = serve_batch.selftest(batcher, policy)
    print(f"[modeltest] 自检后显存 {gpu_mib()} MiB", flush=True)
    rng = np.random.default_rng(1)
    obs = {"observation/image": rng.integers(0, 255, (224, 224, 3), dtype=np.uint8),
           "observation/wrist_image": rng.integers(0, 255, (224, 224, 3), dtype=np.uint8),
           "observation/state": rng.normal(size=8) * 0.1, "prompt": "put the bowl on the stove"}
    timing = []
    for b in [int(x) for x in a.batches.split(",") if x]:
        start = time.monotonic()
        batcher.infer([obs] * b)
        first = time.monotonic() - start
        runs = []
        for _ in range(3):
            start = time.monotonic()
            out = batcher.infer([obs] * b)
            runs.append(1000 * (time.monotonic() - start))
        act = np.asarray(out[0]["actions"])
        assert np.isfinite(act).all(), "动作里有非数"
        timing.append(f"批{b} {min(runs):.0f}ms")
        print(f"[modeltest] 批 {b}：编译 {first:.0f} 秒，前向 {min(runs):.0f} 毫秒，显存 {gpu_mib()} MiB，"
              f"动作形状 {act.shape}", flush=True)
    if not ok:
        raise RuntimeError("单个推理和批量推理的动作不一致（见上面的 BATCH_SELFTEST）")
    print(f"PI05_MODELTEST OK 显卡 {jax.devices()[0]}，{'，'.join(timing)}，显存峰值约 {gpu_mib()} MiB", flush=True)
except BaseException as exc:      # 显存不够、段错误以外的任何失败都给出一行明确的结论
    import traceback
    traceback.print_exc()
    print(f"PI05_MODELTEST FAIL {type(exc).__name__}: {str(exc)[:300]}", flush=True)
    sys.exit(1)
