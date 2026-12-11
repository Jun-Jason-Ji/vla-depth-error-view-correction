"""Round 12 self-test on the local simulator (no policy): checks libero_eval_n.py against libero_eval.py.

    python round12_selftest.py <bundle/a100> <out_dir>

For yaw+45 and pitch+20, exact depth / 1% noise / sensor-like error k=2, three consecutive frames per case:
  1. the hole mask equals the forward warp's own (asserted inside libero_eval_n at every frame)
  2. xinp and xbf leave every transferred pixel exactly as the plain forward warp wrote it
  3. xbf's hole pixels equal the backward warp's output on the same draws
  4. xoga changes exactly as many transferred pixels as there are holes (or all of them) and no hole pixel
  5. after each call the random generator is where the plain forward warp leaves it (noise draws stay paired
     with the reference cells)
Also writes example images and the mean colour error against the true training view (image level only).
"""
import json
import pathlib
import sys

import numpy as np

A100, OUT = sys.argv[1], pathlib.Path(sys.argv[2])
sys.path.insert(0, A100)
sys.argv = [sys.argv[0]]                       # no --mode tokens at import; modes are switched below
import libero_eval as le  # noqa: E402
import libero_eval_n as ln  # noqa: E402
import cv2  # noqa: E402
import mujoco  # noqa: E402
from libero.libero import benchmark, get_libero_path  # noqa: E402
from libero.libero.envs import OffScreenRenderEnv  # noqa: E402

BASE = le.Warp.__mro__[-2]                     # the original libero_eval.Warp (le.Warp is now WarpN)
assert BASE.__name__ == "Warp" and ln.WarpN is le.Warp
N = le.RENDER
ERR = {"exact": {}, "dn1": dict(depth_noise=0.01), "sn2": dict(sensor=2.0)}


def render(env):
    rgb, dep = env.sim.render(width=N, height=N, camera_name="agentview", depth=True)
    return np.ascontiguousarray(rgb[::-1]), np.ascontiguousarray(dep[::-1])


def setmode(fill=None, area=False):
    ln.N.update(fill=fill, area=area)
    ln.ACTIVE = fill is not None or area


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows, checks = [], 0
    for suite_name, task_id in (("libero_object", 0), ("libero_spatial", 3), ("libero_goal", 6), ("libero_10", 9)):
        suite = benchmark.get_benchmark_dict()[suite_name]()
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
            env.step(le.DUMMY_ACTION)
        m = env.sim.model._model
        cid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
        pos0, quat0 = m.cam_pos[cid].copy(), m.cam_quat[cid].copy()
        G, _ = render(env)
        for cam_spec in ("yaw+45", "pitch+20"):
            m.cam_pos[cid], m.cam_quat[cid] = pos0, quat0
            env.sim.forward()
            camera = le.Camera(le.parse_camera(cam_spec))
            camera.apply(env)
            view, dep = render(env)
            for ename, kw in ERR.items():
                def mk(cls, **extra):
                    return cls(env, camera, "depth", N, rng=np.random.default_rng([7, task_id, 0, 3]), **kw, **extra)

                setmode()
                fwd, bwd = mk(BASE), mk(BASE, robust="rwo")
                setmode("inpaint"); inp = mk(ln.WarpN)
                setmode("backward"); xbf = mk(ln.WarpN)
                setmode(None, True); oga = mk(ln.WarpN)
                for frame in range(3):
                    setmode()
                    f, b = fwd(view, dep), bwd(view, dep)
                    hole_frac = fwd.stats["plane_frac"][-1]
                    hole = inp._n_holes(view, dep)                  # mask for the draw the next calls use (state restored)
                    setmode("inpaint"); i = inp(view, dep)
                    setmode("backward"); x = xbf(view, dep)
                    setmode(None, True); o = oga(view, dep)
                    for w in (inp, xbf, oga):                       # 5. generators stay in step with the plain warp
                        assert w.rng.bit_generator.state == fwd.rng.bit_generator.state, (cam_spec, ename, frame)
                        assert abs(w.stats["plane_frac"][-1] - hole_frac) < 1e-12
                        assert len(w.stats["plane_frac"]) == frame + 1, "statistics of the probe calls were not removed"
                    ch_i, ch_x, ch_o = (np.any(v != f, -1) for v in (i, x, o))
                    n_hole = int(hole.sum())
                    assert abs(hole.mean() - hole_frac) < 1e-12                                   # 1
                    assert not (ch_i & ~hole).any() and not (ch_x & ~hole).any(), "a transferred pixel was changed"  # 2
                    assert np.all(x[hole] == b[hole]), "xbf: a hole pixel is not the backward warp's colour"      # 3
                    assert not (ch_o & hole).any(), "xoga changed a hole pixel"                                  # 4
                    assert abs(oga.stats["n_area_frac"][-1] - min(n_hole, N * N - n_hole) / (N * N)) < 1e-9
                    checks += 1
                e = lambda img: round(float(np.abs(img.astype(np.float32) - G.astype(np.float32)).mean()), 2)  # noqa: E731
                rows.append(dict(suite=suite_name, task=task_id, cam=cam_spec, err=ename, hole=round(hole_frac, 4),
                                 forward=e(f), xinp=e(i), xbf=e(x), backward=e(b), xoga=e(o), raw=e(view)))
                print(json.dumps(rows[-1]), flush=True)
                if suite_name == "libero_object" and cam_spec == "yaw+45":
                    strip = np.concatenate([G, f, i, x, b], 1)
                    cv2.imwrite(str(OUT / f"{ename}_truth_forward_xinp_xbf_backward.png"), strip[..., ::-1])
        env.close()
    (OUT / "selftest.json").write_text(json.dumps(rows, indent=1))
    print("OK", checks, "frame checks passed")


if __name__ == "__main__":
    main()
