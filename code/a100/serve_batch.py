"""批量推理的策略服务：协议与 openpi 的 serve_policy.py 完全一样，客户端不用改。

原来的服务一次只算一个请求，很多仿真进程同时请求时都在排队。这个服务把同时到达的请求
攒成一批，显卡一次前向算完，再把结果分发回各自的连接。

    cd openpi && uv run --no-sync python a100/serve_batch.py --port 8765

做法：
  - 每个请求各自做输入预处理（和 Policy.infer 相同的变换），然后沿第 0 维叠起来；
  - 批大小补齐到 1/2/4/8/16/32 这几档（用最后一个请求重复填充），每档只编译一次；
  - 模型输出按请求拆开，各自做输出后处理。
启动时自检：同一个观测、同一份噪声，单个推理和批量推理的动作应当一致，结果打印为 BATCH_SELFTEST。
"""
import argparse
import asyncio
import concurrent.futures
import http
import queue
import logging
import time
import traceback

import numpy as np

BUCKETS = (1, 2, 4, 8, 16, 32, 64)
logger = logging.getLogger("serve_batch")


def stack_tree(items):
    """把结构相同的若干个嵌套字典沿新的第 0 维叠起来。"""
    first = items[0]
    if isinstance(first, dict):
        return {k: stack_tree([it[k] for it in items]) for k in first}
    return np.stack([np.asarray(it) for it in items])


def index_tree(tree, i):
    if isinstance(tree, dict):
        return {k: index_tree(v, i) for k, v in tree.items()}
    return np.asarray(tree[i])


class Batcher:
    """policy：openpi 的 Policy（JAX 模型）。sample：可替换的前向函数，本机自检时用假的。"""

    def __init__(self, policy, max_batch, sample=None):
        self.policy = policy
        self.max_batch = max_batch
        self.sample = sample or self._sample_jax
        self.sizes = []                  # 每次前向的真实请求数，用来看批量是否起作用

    def _sample_jax(self, inputs, noise=None):
        import jax
        import jax.numpy as jnp
        from openpi.models import model as _model
        p = self.policy
        inputs = jax.tree.map(jnp.asarray, inputs)
        p._rng, rng = jax.random.split(p._rng)
        kwargs = dict(p._sample_kwargs)
        if noise is not None:
            kwargs["noise"] = jnp.asarray(noise)
        actions = p._sample_actions(rng, _model.Observation.from_dict(inputs), **kwargs)
        return np.asarray(actions)

    def prepare(self, obs):
        def copy(x):
            return {k: copy(v) for k, v in x.items()} if isinstance(x, dict) else x
        return self.policy._input_transform(copy(obs))

    def infer(self, obs_list, noise=None):
        n = len(obs_list)
        inputs = [self.prepare(o) for o in obs_list]
        size = next(b for b in BUCKETS if b >= n)
        padded = inputs + [inputs[-1]] * (size - n)
        if noise is not None:
            noise = np.concatenate([noise, np.repeat(noise[-1:], size - n, 0)])
        batch = stack_tree(padded)
        start = time.monotonic()
        actions = self.sample(batch, noise)
        ms = (time.monotonic() - start) * 1000
        self.sizes.append(n)
        outs = []
        for i in range(n):
            out = self.policy._output_transform({"state": np.asarray(batch["state"][i]), "actions": np.asarray(actions[i])})
            out["policy_timing"] = {"infer_ms": ms, "batch": n}
            outs.append(out)
        return outs


class MainThread(concurrent.futures.Executor):
    """把活交回主线程去做。模型的编译和前向都留在主线程，和 openpi 原来的服务一样
    （11-29：放在工作线程里跑，进程在第一次批量前向时无声退出）。"""

    def __init__(self):
        self.q = queue.Queue()

    def submit(self, fn, *args):
        fut = concurrent.futures.Future()
        self.q.put((fut, fn, args))
        return fut

    def run_forever(self):
        while True:
            fut, fn, args = self.q.get()
            try:
                fut.set_result(fn(*args))
            except BaseException as exc:
                fut.set_exception(exc)


class Server:
    def __init__(self, batcher, port, wait_ms, metadata):
        self.batcher, self.port, self.wait, self.metadata = batcher, port, wait_ms / 1000, metadata or {}
        self.pool = MainThread()                                  # 显卡上同一时刻只跑一批

    async def run(self):
        import websockets.asyncio.server as ws_server
        self.queue = asyncio.Queue()
        asyncio.create_task(self.loop())
        async with ws_server.serve(self.handler, "0.0.0.0", self.port, compression=None, max_size=None,
                                   process_request=self.health) as server:
            logger.info("批量策略服务就绪，端口 %s，最大批 %s", self.port, self.batcher.max_batch)
            await server.serve_forever()

    @staticmethod
    def health(connection, request):
        if request.path == "/healthz":
            return connection.respond(http.HTTPStatus.OK, "OK\n")
        return None

    async def loop(self):
        loop = asyncio.get_running_loop()
        last_log = time.monotonic()
        while True:
            items = [await self.queue.get()]
            deadline = time.monotonic() + self.wait
            while len(items) < self.batcher.max_batch:
                try:                                              # 已经在排队的直接取；没有就最多再等一小会儿
                    items.append(self.queue.get_nowait())
                except asyncio.QueueEmpty:
                    left = deadline - time.monotonic()
                    if left <= 0:
                        break
                    try:
                        items.append(await asyncio.wait_for(self.queue.get(), left))
                    except asyncio.TimeoutError:
                        break
            try:
                outs = await loop.run_in_executor(self.pool, self.batcher.infer, [o for o, _ in items])
                for (_, fut), out in zip(items, outs):
                    if not fut.done():
                        fut.set_result(out)
            except Exception as exc:
                logger.exception("批量推理出错")
                for _, fut in items:
                    if not fut.done():
                        fut.set_exception(exc)
            if time.monotonic() - last_log > 60 and self.batcher.sizes:
                s = self.batcher.sizes
                logger.info("最近 %d 次前向，平均每批 %.1f 个请求，最大 %d", len(s), sum(s) / len(s), max(s))
                self.batcher.sizes = []
                last_log = time.monotonic()

    async def handler(self, websocket):
        import websockets
        from openpi_client import msgpack_numpy
        packer = msgpack_numpy.Packer()
        await websocket.send(packer.pack(self.metadata))
        while True:
            try:
                obs = msgpack_numpy.unpackb(await websocket.recv())
                start = time.monotonic()
                fut = asyncio.get_running_loop().create_future()
                await self.queue.put((obs, fut))
                out = await fut
                out["server_timing"] = {"infer_ms": (time.monotonic() - start) * 1000}
                await websocket.send(packer.pack(out))
            except websockets.ConnectionClosed:
                break
            except Exception:
                await websocket.send(traceback.format_exc())
                await websocket.close(code=1011, reason="Internal server error. Traceback included in previous frame.")
                raise


def selftest(batcher, policy):
    """同一个观测、同一份噪声：原版单个推理 与 批量推理（批 1 和批 4）的动作应当一致。"""
    rng = np.random.default_rng(0)
    obs = [{"observation/image": rng.integers(0, 255, (224, 224, 3), dtype=np.uint8),
            "observation/wrist_image": rng.integers(0, 255, (224, 224, 3), dtype=np.uint8),
            "observation/state": rng.normal(size=8) * 0.1,
            "prompt": p} for p in ("pick up the black bowl and place it on the plate", "open the middle drawer of the cabinet",
                                   "put the bowl on the stove")]
    m = policy._model
    noise = rng.normal(size=(len(obs), m.action_horizon, m.action_dim)).astype(np.float32)
    single = [policy.infer(o, noise=noise[i])["actions"] for i, o in enumerate(obs)]
    worst = 0.0
    for group in ([0], [0, 1, 2]):
        outs = batcher.infer([obs[i] for i in group], noise=noise[group])
        for i, out in zip(group, outs):
            worst = max(worst, float(np.abs(np.asarray(out["actions"]) - np.asarray(single[i])).max()))
    scale = float(np.abs(np.asarray(single)).max())
    ok = worst < 5e-2 * max(scale, 1e-6)
    print(f"BATCH_SELFTEST {'OK' if ok else 'MISMATCH'} 最大差 {worst:.2e}，动作幅度 {scale:.2e}", flush=True)
    batcher.sizes = []
    return ok


def rss_gib():
    try:
        for line in open("/proc/self/status"):
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 2**20
    except OSError:
        pass
    return float("nan")


def warmup(batcher):
    """就绪之前把各档批大小都编译一遍：编译时内存会冲高，这时仿真进程还没开（11-29 第一次批量前向时被内核杀掉）。"""
    rng = np.random.default_rng(1)
    obs = {"observation/image": rng.integers(0, 255, (224, 224, 3), dtype=np.uint8),
           "observation/wrist_image": rng.integers(0, 255, (224, 224, 3), dtype=np.uint8),
           "observation/state": rng.normal(size=8) * 0.1, "prompt": "put the bowl on the stove"}
    for b in BUCKETS:
        if b > batcher.max_batch:
            break
        start = time.monotonic()
        batcher.infer([obs] * b)
        first = time.monotonic() - start
        start = time.monotonic()
        batcher.infer([obs] * b)
        print(f"BATCH_WARMUP 批 {b}：编译 {first:.1f} 秒，前向 {1000 * (time.monotonic() - start):.0f} 毫秒，"
              f"进程内存 {rss_gib():.1f} GiB", flush=True)
    batcher.sizes = []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--max-batch", type=int, default=32)
    ap.add_argument("--wait-ms", type=float, default=8.0, help="第一个请求到了以后最多再等这么久凑批")
    ap.add_argument("--config", default="pi05_libero")
    ap.add_argument("--dir", default="gs://openpi-assets/checkpoints/pi05_libero")
    ap.add_argument("--env", default="LIBERO", help="只为了和 serve.py 的参数写法一致，不起作用")
    ap.add_argument("--no-selftest", action="store_true")
    a = ap.parse_args()
    assert a.max_batch <= BUCKETS[-1]
    logging.basicConfig(level=logging.INFO, force=True)
    logging.getLogger("websockets.server").setLevel(logging.WARNING)

    import lerobot.common.datasets.lerobot_dataset  # noqa: F401  必须在 openpi.policies 之前，否则这台机器上段错误
    from openpi.policies import policy_config
    from openpi.training import config as _config

    policy = policy_config.create_trained_policy(_config.get_config(a.config), a.dir)
    batcher = Batcher(policy, a.max_batch)
    if not a.no_selftest and not selftest(batcher, policy):
        raise SystemExit("批量推理和单个推理的结果不一致，不启动服务")
    warmup(batcher)
    import threading
    server = Server(batcher, a.port, a.wait_ms, policy.metadata)

    def net():
        try:
            asyncio.run(server.run())
        finally:
            import os
            os._exit(1)                                           # 网络线程退出就整个退出，不留半死的进程

    threading.Thread(target=net, daemon=True).start()
    server.pool.run_forever()


if __name__ == "__main__":
    main()
