"""第六轮第 1 步：校正后的画面离真正的训练视角画面有多远（不跑策略）。
对每个场景：在训练视角渲染真画面 G；把相机挪开，渲染偏移画面和深度；用旧搬法 / 新搬法（rw）加各种深度误差校正，
和 G 比平均颜色差（全图、桌面以上的区域），并记下直接搬到 / 补缝 / 用平面结果补的像素比例。
    python diag.py <bundle/a100> <out_dir> [任务编号,...]
"""
import json
import pathlib
import sys
import time

import numpy as np

A100, OUT = sys.argv[1], pathlib.Path(sys.argv[2])
TASKS = [int(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else [0, 3, 6, 9]
sys.path.insert(0, A100)
import libero_eval as le  # noqa: E402
import cv2  # noqa: E402
import mujoco  # noqa: E402
from libero.libero import benchmark, get_libero_path  # noqa: E402
from libero.libero.envs import OffScreenRenderEnv  # noqa: E402

N = le.RENDER
SUITES = ["libero_spatial", "libero_object", "libero_goal", "libero_10"]
CAMS = ["yaw+20", "yaw+30", "yaw+45", "yaw+60", "pitch+20"]
VARIANTS = {                        # 名字 -> (Warp 参数, 标定误差)
    "clean": ({}, {}),
    "dn1": (dict(depth_noise=0.01), {}),
    "dn3": (dict(depth_noise=0.03), {}),
    "dn1+med": (dict(depth_noise=0.01, median=True), {}),
    "dn3+med": (dict(depth_noise=0.03, median=True), {}),
    "dh30": (dict(holes=0.30), {}),
    "dh30+fill": (dict(holes=0.30, fill=True), {}),
    "ds5": (dict(smooth=0.05), {}),
    "dsc10": (dict(scale=1.10), {}),
    "dscm5": (dict(scale=0.95), {}),
    "erot5": ({}, {"erot": 5.0}),
    "etr5": ({}, {"etr": 5.0}),
    "combo": (dict(depth_noise=0.01, holes=0.10), {"erot": 2.0, "etr": 2.0}),
}
SAVE = {("yaw+45", "clean"), ("yaw+45", "dn3"), ("yaw+45", "dn3+med"), ("yaw+45", "dh30"), ("pitch+20", "dn3")}


def render(env):
    rgb, dep = env.sim.render(width=N, height=N, camera_name="agentview", depth=True)
    return np.ascontiguousarray(rgb[::-1]), np.ascontiguousarray(dep[::-1])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "img").mkdir(exist_ok=True)
    rec = (OUT / "diag.jsonl").open("w")
    for suite_name in SUITES:
        suite = benchmark.get_benchmark_dict()[suite_name]()
        for task_id in TASKS:
            tic = time.time()
            task = suite.get_task(task_id)
            bddl = pathlib.Path(get_libero_path("bddl_files")) / task.problem_folder / task.bddl_file
            init = pathlib.Path(get_libero_path("init_states")) / task.problem_folder / task.init_states_file
            import torch
            inits = torch.load(init, weights_only=False)
            env = OffScreenRenderEnv(bddl_file_name=str(bddl), camera_heights=N, camera_widths=N, camera_depths=True)
            env.seed(7)
            env.reset()
            env.set_init_state(inits[0])
            for _ in range(10):
                obs, *_ = env.step(le.DUMMY_ACTION)
            m = env.sim.model._model
            cid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
            pos0, quat0 = m.cam_pos[cid].copy(), m.cam_quat[cid].copy()
            G, _ = render(env)
            same = np.abs(G.astype(int) - obs["agentview_image"][::-1].astype(int)).mean()
            assert same < 1.0, f"渲染的朝向和观测不一致：{same}"
            # 桌面以上的区域（物体、机械臂）：在训练视角用真实深度反投影
            cam0 = le.Camera({})
            cam0.apply(env)
            w0 = le.Warp(env, cam0, "depth", N)
            _, d0 = render(env)
            from robosuite.utils.camera_utils import get_real_depth_map
            z0 = np.asarray(get_real_depth_map(env.sim, d0), np.float64)
            pts0 = w0.pn + (w0.ray * z0[..., None]) @ w0.rn.T
            obj = pts0[..., 2] > w0.plane_z + 0.01
            for cam_spec in CAMS:
                m.cam_pos[cid], m.cam_quat[cid] = pos0, quat0
                env.sim.forward()
                camera = le.Camera(le.parse_camera(cam_spec))
                camera.apply(env)
                view, dep = render(env)
                key = (7, task_id, 0)

                def score(img):
                    e = np.abs(img.astype(np.float32) - G.astype(np.float32)).mean(-1)
                    return round(float(e.mean()), 2), round(float(e[obj].mean()), 2)

                def hf(img):
                    """杂点多少：灰度图减去轻微模糊后的平均绝对值（全图）。"""
                    g = img.astype(np.float32).mean(-1)
                    return round(float(np.abs(g - cv2.GaussianBlur(g, (0, 0), 1.0)).mean()), 3)

                plane = le.Warp(env, camera, "plane", N)(view)
                for name, img in (("raw", view), ("plane", plane), ("G", G)):
                    a, b = score(img)
                    rec.write(json.dumps(dict(suite=suite_name, task=task_id, cam=cam_spec, var=name, method="-",
                                              mae=a, mae_obj=b, hf=hf(img))) + "\n")
                for var, (kw, cal) in VARIANTS.items():
                    belief, _ = le.calib_belief(camera, cal, key)
                    for method in ("old", "rw", "rwo"):
                        w = le.Warp(env, camera, "depth", N, belief=belief, rng=np.random.default_rng([*key, 3]),
                                    robust=False if method == "old" else method, **kw)
                        img = w(view, dep)
                        a, b = score(img)
                        s = w.summary()
                        rec.write(json.dumps(dict(suite=suite_name, task=task_id, cam=cam_spec, var=var,
                                                  method=method, mae=a, mae_obj=b, hf=hf(img),
                                                  hit=s.get("hit_frac"), crack=s.get("crack_frac"),
                                                  plane=s.get("plane_frac"), occ=s.get("occ_frac"),
                                                  px_med=s.get("px_med"))) + "\n")
                        if (cam_spec, var) in SAVE and task_id == TASKS[0]:
                            cv2.imwrite(str(OUT / "img" / f"{suite_name}_{cam_spec}_{var}_{method}.png"), img[..., ::-1])
                if task_id == TASKS[0] and cam_spec in ("yaw+45", "pitch+20"):
                    cv2.imwrite(str(OUT / "img" / f"{suite_name}_{cam_spec}_raw.png"), view[..., ::-1])
            if task_id == TASKS[0]:
                cv2.imwrite(str(OUT / "img" / f"{suite_name}_G.png"), G[..., ::-1])
            rec.flush()
            env.close()
            print(f"{suite_name} task {task_id}: {time.time() - tic:.0f} s", flush=True)


if __name__ == "__main__":
    main()
