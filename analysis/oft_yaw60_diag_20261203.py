"""2026-12-03 diagnosis: why does OpenVLA-OFT do worse with the backward warp (rwo) than with the forward warp (old)
at yaw +60 deg, while pi0.5 gains most there?

Both policies receive identical warped images (warp statistics in the records match), so the question is which part
of the rwo image OFT reacts to. Open-loop counterfactual test: OFT is rolled out with the ground-truth training-view
image (camera restored to the nominal pose, same simulator state). At every inference point OFT is also queried with
other versions of the third-person image; the wrist image, state and prompt are unchanged. For each version we record
how far its 8-step action chunk is from the ground-truth chunk.

Versions: gt, base (uncorrected displaced view), old, rwo, and hybrids that put ground truth into one region:
  rwo_gt_have   transferred pixels (backward-sampled colours) <- gt
  rwo_gt_crack  pixels filled by the 12-px depth dilation <- gt
  rwo_gt_plane  pixels outside the displaced view (plane-image fill) <- gt
  rwo_gt_occ    occluded pixels (inpainted) <- gt
  old_gt_hole   old warp's plane-filled holes <- gt

Run inside the local sim env with the OFT server on port 8765 (4-bit locally; the V100 used bf16):
    sim_run oft_yaw60_diag_20261203.py <libero_eval.py dir> <out dir> [cam:suite:tasks ...]
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, sys.argv[1])
import libero_eval as L  # noqa: E402
import cv2  # noqa: E402
import mujoco  # noqa: E402

OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
JOBS = sys.argv[3:] or ["yaw+60:libero_object:0-9", "yaw+60:libero_spatial:0-9", "pitch+20:libero_object:0-4",
                        "pitch+20:libero_spatial:0-4"]
import os
MAX_T = int(os.environ.get("DIAG_MAX_T", 120))   # policy steps per episode
MIN_Q = int(os.environ.get("DIAG_MIN_Q", 0))     # query the other image versions only from this step on
from libero.libero import benchmark, get_libero_path  # noqa: E402
from libero.libero.envs import OffScreenRenderEnv  # noqa: E402


class MaskWarp(L.Warp):
    """Same warps; additionally keeps the region masks of the last frame in self.masks."""

    def __call__(self, rgb, depth=None):
        self.masks = {}
        img = super().__call__(rgb, depth)
        if not self.robust:                                  # old warp: recompute its hit/crack/hole masks
            from robosuite.utils.camera_utils import get_real_depth_map
            z = np.maximum(np.asarray(get_real_depth_map(self.sim, depth.reshape(self.n, self.n)), np.float64), 1e-3)
            pts = self.ps + (self.ray * z[..., None]) @ self.rs.T
            x, y, ok = self._project(pts, self.pn, self.rn)
            xi, yi = np.rint(x).astype(int), np.rint(y).astype(int)
            ok &= (xi >= 0) & (xi < self.n) & (yi >= 0) & (yi < self.n)
            hit = np.zeros((self.n, self.n), np.uint8)
            hit[yi[ok], xi[ok]] = 1
            cnt = cv2.blur(hit.astype(np.float32), (3, 3))
            crack = (hit == 0) & (cnt > 5.5 / 9)
            self.masks = dict(hit=hit.astype(bool), crack=crack, hole=(hit == 0) & ~crack)
        return img

    def _robust(self, rgb, z, out, xi, yi, zn, ok):
        img = super()._robust(rgb, z, out, xi, yi, zn, ok)
        n = self.n                                           # recompute the masks exactly as _robust does
        zt = np.full(n * n, np.inf, np.float32)
        np.minimum.at(zt, yi[ok] * n + xi[ok], zn[ok].astype(np.float32))
        zt = zt.reshape(n, n)
        have = np.isfinite(zt)
        zt = np.where(have, zt, 0).astype(np.float32)
        filled = have.copy()
        k = np.ones((3, 3), np.uint8)
        for _ in range(self.RW_FILL):
            if filled.all():
                break
            grow = cv2.dilate(zt, k)
            new = ~filled & (grow > 0)
            zt[new] = grow[new]
            filled |= new
        zt = cv2.medianBlur(zt, 5)
        zt = np.where(filled, zt, 0)
        pts = self.pn + (self.ray * zt[..., None].astype(np.float64)) @ self.rn.T
        mx, my, vis = self._project(pts, self.ps, self.rs)
        inside = filled & (zt > 0) & vis & (mx > -0.5) & (mx < n - 0.5) & (my > -0.5) & (my < n - 0.5)
        fx, fy = np.where(inside, mx, -10).astype(np.float32), np.where(inside, my, -10).astype(np.float32)
        zs = cv2.remap(cv2.medianBlur(z.astype(np.float32), 5), fx, fy, cv2.INTER_NEAREST,
                       borderMode=cv2.BORDER_CONSTANT, borderValue=1e3)
        ds = -((pts - self.ps) @ self.rs)[..., 2]
        occ = inside & (zs < ds * (1 - self.RW_OCC) - 0.01)
        self.masks = dict(have=have & inside & ~occ, crack=filled & ~have & inside & ~occ, plane=~inside, occ=occ)
        return img


def put(img, src, m):
    o = img.copy(); o[m] = src[m]; return o


def main():
    pol = L.Remote("127.0.0.1", 8765)
    rec = open(OUT / "points.jsonl", "a", encoding="utf-8")
    done = {(r["cam"], r["suite"], r["task"]) for r in map(json.loads, open(OUT / "points.jsonl", encoding="utf-8"))
            if r.get("end")} if (OUT / "points.jsonl").stat().st_size else set()
    for job in JOBS:
        cam, sname, tasks = job.split(":")
        a, b = map(int, tasks.split("-"))
        suite = benchmark.get_benchmark_dict()[sname]()
        for task_id in range(a, b + 1):
            if (cam, sname, task_id) in done:
                continue
            task = suite.get_task(task_id)
            bddl = Path(get_libero_path("bddl_files")) / task.problem_folder / task.bddl_file
            f = Path(get_libero_path("init_states")) / task.problem_folder / task.init_states_file
            inits = np.load(f.with_name(f.name + ".npy"))
            env = OffScreenRenderEnv(bddl_file_name=str(bddl), camera_heights=L.RENDER, camera_widths=L.RENDER,
                                     camera_depths=True)
            env.seed(7)
            env.reset(); env.set_init_state(inits[0])
            camera = L.Camera(L.parse_camera(cam)); camera.apply(env)
            warps = {m: MaskWarp(env, camera, "depth", L.RENDER, rng=np.random.default_rng(0), robust=r)
                     for m, r in (("old", False), ("rwo", "rwo"))}
            m_ = env.sim.model._model
            cid = mujoco.mj_name2id(m_, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
            for _ in range(10):
                o, *_ = env.step(L.DUMMY_ACTION)
            t, success, k = 0, False, 0
            t0 = time.time()
            while t < MAX_T and not success:
                view = np.ascontiguousarray(o["agentview_image"][::-1])
                dep = o["agentview_depth"][::-1]
                outs = {w: warps[w](view, dep) for w in warps}
                mk = {w: warps[w].masks for w in warps}
                p_s, q_s = m_.cam_pos[cid].copy(), m_.cam_quat[cid].copy()
                pn, rn = camera.nominal
                q = np.zeros(4); mujoco.mju_mat2Quat(q, rn.reshape(-1))
                m_.cam_pos[cid], m_.cam_quat[cid] = pn, q
                env.sim.forward()
                gt = np.ascontiguousarray(env.sim.render(camera_name="agentview", width=L.RENDER, height=L.RENDER)[::-1])
                m_.cam_pos[cid], m_.cam_quat[cid] = p_s, q_s
                env.sim.forward()
                rw, od = outs["rwo"], outs["old"]
                V = dict(gt=gt, base=view, old=od, rwo=rw,
                         rwo_gt_have=put(rw, gt, mk["rwo"]["have"]), rwo_gt_crack=put(rw, gt, mk["rwo"]["crack"]),
                         rwo_gt_plane=put(rw, gt, mk["rwo"]["plane"]), rwo_gt_occ=put(rw, gt, mk["rwo"]["occ"]),
                         old_gt_hole=put(od, gt, mk["old"]["hole"]))
                wrist = L.resize_pad(np.ascontiguousarray(o["robot0_eye_in_hand_image"][::-1, ::-1]), 256)
                state = np.concatenate((o["robot0_eef_pos"], L.quat2axisangle(o["robot0_eef_quat"]), o["robot0_gripper_qpos"]))
                acts = {}
                if t < MIN_Q:
                    V = {"gt": gt}
                for name, im in V.items():
                    req = {"observation/image": L.resize_pad(np.ascontiguousarray(im[:, ::-1]), 256),
                           "observation/wrist_image": wrist, "observation/state": state,
                           "prompt": str(task.language), "suite": sname}
                    acts[name] = np.asarray(pol.infer(req))[:8]
                g = acts["gt"]
                if t < MIN_Q:
                    for act in g:
                        o, _, d, _ = env.step(np.asarray(act).tolist())
                        t += 1
                        if d:
                            success = True
                            break
                    k += 1
                    continue
                row = dict(cam=cam, suite=sname, task=task_id, t=t,
                           frac={w: {r: float(v.mean()) for r, v in mk[w].items()} for w in mk},
                           dev={n: float(np.abs(a_[:, :6] - g[:, :6]).mean()) for n, a_ in acts.items()},
                           dev_xyz={n: float(np.abs(a_[:, :3] - g[:, :3]).mean()) for n, a_ in acts.items()},
                           grip={n: float((np.sign(a_[:, 6]) != np.sign(g[:, 6])).mean()) for n, a_ in acts.items()},
                           mae={n: float(np.abs(im.astype(float) - gt.astype(float)).mean()) for n, im in V.items()})
                rec.write(json.dumps(row) + "\n"); rec.flush()
                if k in (0, 6, 12) and sname == "libero_object" or (k == 0):
                    mapimg = np.zeros_like(rw)
                    for r, c in (("have", (90, 90, 90)), ("crack", (0, 170, 255)), ("plane", (255, 60, 60)), ("occ", (255, 220, 0))):
                        mapimg[mk["rwo"][r]] = c
                    Image.fromarray(np.concatenate([gt, od, rw, mapimg, view], 1)).save(
                        OUT / f"{cam}_{sname}_t{task_id}_s{t}.png")
                for act in g:                                 # execute the ground-truth chunk
                    o, _, d, _ = env.step(np.asarray(act).tolist())
                    t += 1
                    if d:
                        success = True
                        break
                k += 1
            rec.write(json.dumps(dict(cam=cam, suite=sname, task=task_id, end=True, success=success, steps=t,
                                      seconds=round(time.time() - t0, 1))) + "\n"); rec.flush()
            print(cam, sname, task_id, "gt-driven success", success, t, f"{time.time() - t0:.0f}s", flush=True)
            env.close()


if __name__ == "__main__":
    if not (OUT / "points.jsonl").exists():
        (OUT / "points.jsonl").write_text("")
    main()
