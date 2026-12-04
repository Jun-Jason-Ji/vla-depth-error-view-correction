"""OpenVLA-OFT 的策略服务：协议和 openpi 的服务一样（websocket + msgpack，/healthz），libero_eval.py 不用改。

    oftenv/bin/python a100/oft_server.py --port 8765 --ckpt models/openvla-7b-oft-finetuned-libero-spatial-object-goal-10

模型、预处理和动作后处理都直接调用 openvla-oft 仓库自己的函数（提交 e4287e94），和它的 LIBERO 评测脚本
run_libero_eval.py 一样：
  - 第三人称和手腕画面都是旋转 180 度后的 256×256 原图（libero_eval.py --resize 256），
    这里按训练数据的做法 JPEG 编解码、lanczos 缩到 224，再取中心 90% 面积放大回 224；
  - 状态 8 维：末端位置、轴角、两指位置；按任务集的统计量归一化（请求里带 suite，libero_eval.py --send-suite）；
  - 一次出 8 步动作，夹爪二值化后取反（OpenVLA 训练时 0 = 合上）。
每秒约 7 个请求（第六轮的步数按每 8 步推理一次折算），一个请求一次前向就够，不做批量。
启动时自检：同一个观测连算两次，动作应当完全一样，打印 OFT_SELFTEST 和每次前向的毫秒数。
"""
import argparse
import asyncio
import copy
import logging
import os
import sys
import threading
import time
import types

import numpy as np

os.environ.setdefault("HF_HUB_OFFLINE", "1")          # 权重在本地；不让 huggingface_hub 去连网
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from serve_batch import Server, rss_gib  # noqa: E402  只用到 numpy，和 openpi 无关

logger = logging.getLogger("oft_server")
SUITES = ("libero_spatial", "libero_object", "libero_goal", "libero_10")


class OFTPolicy:
    def __init__(self, repo, ckpt, load_in_4bit=False):
        sys.path.insert(0, repo)
        # 官方评测在仓库根目录运行：get_vla 从 ./prismatic/ 找模型代码，同步进权重目录（和官方一致）
        os.chdir(repo)
        from experiments.robot import openvla_utils as ou
        from experiments.robot import robot_utils as ru
        self.ou, self.ru = ou, ru
        # 和 run_libero_eval.py 的 GenerateConfig 默认值一致（OFT：L1 回归、两张图、本体状态、中心裁剪）
        self.cfg = types.SimpleNamespace(
            model_family="openvla", pretrained_checkpoint=ckpt, use_l1_regression=True, use_diffusion=False,
            num_diffusion_steps_train=50, num_diffusion_steps_inference=50, use_film=False, num_images_in_input=2,
            use_proprio=True, center_crop=True, num_open_loop_steps=8, lora_rank=32, unnorm_key="",
            load_in_8bit=False, load_in_4bit=load_in_4bit)
        self.vla = ru.get_model(self.cfg)
        self.proprio_projector = ou.get_proprio_projector(self.cfg, self.vla.llm_dim, proprio_dim=8)
        self.action_head = ou.get_action_head(self.cfg, self.vla.llm_dim)
        self.processor = ou.get_processor(self.cfg)
        self.keys = {}
        for s in SUITES:          # run_libero_eval.check_unnorm_key 的做法
            k = s if s in self.vla.norm_stats else f"{s}_no_noops"
            assert k in self.vla.norm_stats, f"{s} 的统计量不在 dataset_statistics.json 里：{list(self.vla.norm_stats)}"
            self.keys[s] = k
        self.metadata = {"policy": "openvla-oft", "checkpoint": os.path.basename(ckpt.rstrip("/")),
                         "unnorm_keys": self.keys}

    def infer(self, obs):
        cfg = copy.copy(self.cfg)
        cfg.unnorm_key = self.keys[str(obs["suite"])]
        img, wrist = np.asarray(obs["observation/image"]), np.asarray(obs["observation/wrist_image"])
        assert img.shape == (256, 256, 3) and wrist.shape == (256, 256, 3), \
            f"要 256×256 的原图（libero_eval.py --resize 256），收到 {img.shape} {wrist.shape}"
        o = {"full_image": img, "wrist_image": wrist, "state": np.asarray(obs["observation/state"], np.float64)}
        start = time.monotonic()
        actions = self.ou.get_vla_action(cfg, self.vla, self.processor, o, str(obs["prompt"]),
                                         action_head=self.action_head, proprio_projector=self.proprio_projector,
                                         use_film=False)
        ms = (time.monotonic() - start) * 1000
        out = []
        for a in actions:         # run_libero_eval.process_action
            a = self.ru.normalize_gripper_action(np.asarray(a), binarize=True)
            out.append(self.ru.invert_gripper_action(a))
        return {"actions": np.stack(out), "policy_timing": {"infer_ms": ms, "batch": 1}}


class Single:
    """给 serve_batch.Server 用的接口：一次只算一个请求。"""

    def __init__(self, policy):
        self.policy, self.max_batch, self.sizes = policy, 1, []

    def infer(self, obs_list):
        self.sizes.extend([1] * len(obs_list))
        return [self.policy.infer(o) for o in obs_list]


def selftest(policy):
    rng = np.random.default_rng(0)
    obs = {"observation/image": rng.integers(0, 255, (256, 256, 3), dtype=np.uint8),
           "observation/wrist_image": rng.integers(0, 255, (256, 256, 3), dtype=np.uint8),
           "observation/state": np.array([-0.05, 0.0, 1.1, 3.1, 0.0, 0.0, 0.039, -0.039]),
           "prompt": "put the bowl on the stove", "suite": "libero_goal"}
    times, outs = [], []
    for _ in range(5):
        start = time.monotonic()
        outs.append(policy.infer(dict(obs))["actions"])
        times.append(1000 * (time.monotonic() - start))
    same = all(np.array_equal(outs[0], o) for o in outs[1:])
    ok = same and outs[0].shape == (8, 7) and np.isfinite(outs[0]).all()
    import torch
    mem = torch.cuda.max_memory_allocated() / 2**20 if torch.cuda.is_available() else 0
    print(f"OFT_SELFTEST {'OK' if ok else 'FAIL'} 动作 {outs[0].shape}，重复一致 {same}，"
          f"每次 {np.median(times[1:]):.0f} 毫秒（第一次 {times[0]:.0f}），显存峰值 {mem:.0f} MiB，"
          f"进程内存 {rss_gib():.1f} GiB", flush=True)
    print("OFT_SELFTEST 第一步动作", np.round(outs[0][0], 4).tolist(), flush=True)
    return ok


def check_env():
    """确认用的是 OFT 要的版本，而不是借来的 openpi 环境里的同名包。"""
    import tensorflow as tf
    import torch
    import transformers
    for m in (torch, transformers, tf):
        print(f"OFT_ENV {m.__name__} {m.__version__} {os.path.dirname(m.__file__)}", flush=True)
    assert transformers.__version__.startswith("4.40"), "transformers 不是 OFT 的 4.40.1 分支"
    assert "oftenv" in transformers.__file__ or os.environ.get("OFT_ALLOW_ANY_ENV"), transformers.__file__


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--repo", default=os.path.join(HERE, "..", "vendor", "openvla-oft"))
    ap.add_argument("--ckpt", default=os.path.join(HERE, "..", "models", "openvla-7b-oft-finetuned-libero-spatial-object-goal-10"))
    ap.add_argument("--load-in-4bit", action="store_true", help="只在本机 8 GB 显卡上自检时用")
    ap.add_argument("--env", default="LIBERO", help="只为了和 serve.py 的参数写法一致，不起作用")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, force=True)
    logging.getLogger("websockets.server").setLevel(logging.WARNING)
    check_env()
    policy = OFTPolicy(os.path.abspath(a.repo), os.path.abspath(a.ckpt), a.load_in_4bit)
    if not selftest(policy):
        raise SystemExit("OFT 自检没有通过，不启动服务")
    server = Server(Single(policy), a.port, 0.0, policy.metadata)

    def net():
        try:
            asyncio.run(server.run())
        finally:
            os._exit(1)

    threading.Thread(target=net, daemon=True).start()
    server.pool.run_forever()


if __name__ == "__main__":
    main()
