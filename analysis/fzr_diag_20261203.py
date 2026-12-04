"""2026-12-03 diagnosis for round 9: why does the forward warp with edge rejection and reference fill (fzr) score so
low even without depth noise? Moves the arm with a fixed action sequence, then at several moments compares each
warp's output with the camera really at the training pose (same simulator state). Run inside the local sim env:
    sim_run fzr_diag_20261203.py <libero_eval.py dir> <out dir>
Writes <out>/diag.json (mean absolute error against ground truth, whole image and per filled region) and PNG sheets."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, sys.argv[1])
import libero_eval as L  # noqa: E402

OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
from libero.libero import benchmark, get_libero_path  # noqa: E402
from libero.libero.envs import OffScreenRenderEnv  # noqa: E402

suite = benchmark.get_benchmark_dict()["libero_goal"]()
res = []
for task_id in (0, 3):
    task = suite.get_task(task_id)
    bddl = Path(get_libero_path("bddl_files")) / task.problem_folder / task.bddl_file
    f = Path(get_libero_path("init_states")) / task.problem_folder / task.init_states_file
    inits = np.load(f.with_name(f.name + ".npy"))
    env = OffScreenRenderEnv(bddl_file_name=str(bddl), camera_heights=L.RENDER, camera_widths=L.RENDER, camera_depths=True)
    env.seed(7)
    env.reset(); env.set_init_state(inits[len(inits) - 1])
    for _ in range(10):
        o, *_ = env.step(L.DUMMY_ACTION)
    ref = np.ascontiguousarray(o["agentview_image"][::-1])
    for cam in ("yaw+45", "pitch+20"):
        env.reset(); env.set_init_state(inits[0])
        camera = L.Camera(L.parse_camera(cam)); camera.apply(env)
        warps = {m: L.Warp(env, camera, "depth", L.RENDER, rng=np.random.default_rng(0), robust=r, ref=ref)
                 for m, r in (("old", False), ("fzr", "fzr"), ("rwo", "rwo"))}
        import mujoco
        m_, cid = env.sim.model._model, None
        cid = mujoco.mj_name2id(m_, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
        acts = [L.DUMMY_ACTION] * 10 + [[0.6, 0.3, -0.4, 0, 0, 0, -1.0]] * 25 + [[-0.5, 0.6, 0.2, 0, 0, 0.3, 1.0]] * 25
        for t, a in enumerate(acts):
            o, *_ = env.step(a)
            if t + 1 not in (10, 35, 60):
                continue
            rgb, dep = np.ascontiguousarray(o["agentview_image"][::-1]), o["agentview_depth"][::-1]
            outs = {k: w(rgb, dep) for k, w in warps.items()}
            # ground truth: same state, camera back at the training pose
            p_s, q_s = m_.cam_pos[cid].copy(), m_.cam_quat[cid].copy()
            pn, rn = camera.nominal
            q = np.zeros(4); mujoco.mju_mat2Quat(q, rn.reshape(-1))
            m_.cam_pos[cid], m_.cam_quat[cid] = pn, q
            env.sim.forward()
            gt = np.ascontiguousarray(env.sim.render(camera_name="agentview", width=L.RENDER, height=L.RENDER)[::-1])
            gt = np.ascontiguousarray(gt[::-1]) if False else gt
            m_.cam_pos[cid], m_.cam_quat[cid] = p_s, q_s
            env.sim.forward()
            row = dict(task=task_id, cam=cam, step=t + 1)
            for k, im in outs.items():
                row[k] = float(np.abs(im.astype(float) - gt.astype(float)).mean())
            row["ref_vs_gt"] = float(np.abs(ref.astype(float) - gt.astype(float)).mean())
            row["ref_frac"] = warps["fzr"].stats["ref_frac"][-1]
            res.append(row)
            print(row, flush=True)
            sheet = np.concatenate([gt, outs["old"], outs["fzr"], outs["rwo"], ref], 1)
            Image.fromarray(sheet).save(OUT / f"t{task_id}_{cam}_s{t + 1}.png")
    env.close()
(OUT / "diag.json").write_text(json.dumps(res, indent=1))
