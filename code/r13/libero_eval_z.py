"""Round 13 (2026-12-10). Extends the libero_eval_n.py chain without touching it. Same command line as libero_eval.py,
preceded by the directory that holds libero_eval*.py.

A. Zone repair (where in the image does the loss sit?). Tokens xz + any of r, o, b (e.g. xzr, xzob), with any depth mode.
   The true training view is rendered and segmented into three zones that partition the image:
     r  the moving robot (links 1-7, hand, gripper)
     o  the task's objects of interest (as listed by the benchmark for the task; all geoms of those bodies)
     b  everything else (table, other objects, background)
   After the correction has produced its image, every pixel of the named zones takes the true training-view colour.
   Zones are defined in the true view, so content the correction wrongly put elsewhere stays where it is.
   Recorded per frame: z_frac_* (zone area), z_wrong_* (share of the zone's pixels that differed by more than 20/255
   before the repair).

B. Consensus over K depth captures (K >= 2). Tokens, with a depth mode that has a per-frame depth error (dnN or snN):
     xkKa  the depth error is drawn K times (K captures of the same instant), the correction is run on each, the
           policy is queried on each of the K images, and the per-dimension median of the K action chunks is executed
     xkKd  control: the K depth captures are fused first (per-pixel median over the captures in which the pixel was
           measured; unmeasured in all K = unmeasured) and the correction and the policy run once
   Recorded per episode: k_dis (mean pairwise distance between the members' motion commands over the executed steps),
   k_grip (share of queries in which the members' gripper commands are not unanimous), k_n.

    python libero_eval_z.py <dir with libero_eval*.py> --suite S --camera C --mode depth+... (libero_eval.py arguments)
"""
import collections
import os
import re
import sys

import numpy as np

sys.path.insert(0, sys.argv.pop(1))
import libero_eval as L       # noqa: E402
import libero_eval_x as LX    # noqa: E402
import libero_eval_n as LN    # noqa: E402,F401


def _arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


REPLAN = int(_arg("--replan", 5))
RESIZE = int(_arg("--resize", L.RESIZE))
Z = dict(zones="", k=0, kind=None)
for t in _arg("--mode", "base").split("+"):
    m = re.fullmatch(r"xz([rob]{1,3})", t)
    if m:
        assert not Z["zones"] and len(set(m.group(1))) == len(m.group(1)), "one xz token, each zone once"
        Z["zones"] = m.group(1)
        L.DEPTH_OPTS.add(t)
    m = re.fullmatch(r"xk(\d)([ad])", t)
    if m:
        assert not Z["k"] and int(m.group(1)) >= 2, "one xk token, K >= 2"
        Z["k"], Z["kind"] = int(m.group(1)), m.group(2)
        L.DEPTH_OPTS.add(t)
ACTIVE = bool(Z["zones"]) or bool(Z["k"])
assert not (Z["zones"] and Z["k"]), "zone repair and consensus are separate cells"
CUR = {}

Base = L.Warp
assert Base.__name__ == "WarpN"


class WarpZ(Base):
    def __init__(self, env, camera, kind, size, **kw):
        super().__init__(env, camera, kind, size, **kw)
        self.z_stats = collections.defaultdict(list)
        if not ACTIVE:
            return
        assert kind == "depth" and self.mono is None
        import mujoco
        mdl = env.sim.model._model
        self._z_cam = camera
        self._z_cid = mujoco.mj_name2id(mdl, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
        names = [mujoco.mj_id2name(mdl, mujoco.mjtObj.mjOBJ_BODY, b) or "" for b in range(mdl.nbody)]
        self._z_rob = np.array([bool(LX.MOVING.search(names[mdl.geom_bodyid[g]])) for g in range(mdl.ngeom)])
        assert self._z_rob.sum() > 10, "no moving robot geoms found"
        interest = [str(x) for x in env.env.obj_of_interest]
        assert interest, "the task lists no objects of interest"

        # An object of interest is a body name prefix. Some tasks list a region of a fixture (e.g. a cabinet's top):
        # then trailing name parts are dropped until some body matches, which selects the fixture or its part.
        keys = []
        for i in interest:
            cand = i
            while cand and not any(nm == cand or nm.startswith(cand + "_") for nm in names):
                cand = cand.rpartition("_")[0]
            if cand:
                keys.append(cand)

        def is_obj(b):                                            # the body or one of its ancestors matches
            while b > 0:
                if any(names[b] == k or names[b].startswith(k + "_") for k in keys):
                    return True
                b = mdl.body_parentid[b]
            return False
        body_obj = np.array([is_obj(b) for b in range(mdl.nbody)])
        self._z_obj = body_obj[mdl.geom_bodyid] & ~self._z_rob
        self.z_info = dict(interest=interest, matched=keys, obj_geoms=int(self._z_obj.sum()), robot_geoms=int(self._z_rob.sum()))
        if Z["k"]:
            assert self.depth_noise > 0 or self.sensor > 0, "xk tokens need a per-frame depth error (dnN or snN)"
            assert self.smooth is None and self.scale == 1.0 and self.holes is None and not self.median and not self.fill

    # ---- A. zones
    def _z_truth(self):
        """True training-view image and the three zone masks (r, o, b) in it."""
        import mujoco
        mdl = self.sim.model._model
        cid = self._z_cid
        p_s, q_s = mdl.cam_pos[cid].copy(), mdl.cam_quat[cid].copy()
        pn, rn = self._z_cam.nominal
        q = np.zeros(4)
        mujoco.mju_mat2Quat(q, np.ascontiguousarray(rn).reshape(-1))
        mdl.cam_pos[cid], mdl.cam_quat[cid] = pn, q
        self.sim.forward()
        try:
            gt = np.ascontiguousarray(self.sim.render(camera_name="agentview", width=self.n, height=self.n)[::-1])
            seg = np.asarray(self.sim.render(camera_name="agentview", width=self.n, height=self.n, segmentation=True))[::-1]
        finally:
            mdl.cam_pos[cid], mdl.cam_quat[cid] = p_s, q_s
            self.sim.forward()
        ids, typ = seg[..., 1], seg[..., 0]
        geom = (typ == int(mujoco.mjtObj.mjOBJ_GEOM)) & (ids >= 0)
        idc = np.clip(ids, 0, len(self._z_rob) - 1)
        rob = geom & self._z_rob[idc]
        obj = geom & self._z_obj[idc]
        return gt, dict(r=rob, o=obj, b=~(rob | obj))

    # ---- B. depth captures
    def _z_capture(self, z_true):
        """One depth capture: the same error steps, in the same order, as libero_eval.Warp.__call__."""
        z = z_true.copy()
        if self.depth_noise > 0:
            z = z * (1 + self.depth_noise * self.rng.standard_normal(z.shape))
        miss = None
        if self.sensor > 0:
            z, miss = self._sensor(z)
        return z, miss

    def _z_fused(self, rgb, depth):
        """xkKd: fuse K captures, then run the unchanged correction once on the fused depth with the error switched off."""
        from robosuite.utils.camera_utils import get_real_depth_map
        mdl = self.sim.model
        z_true = np.asarray(get_real_depth_map(self.sim, depth.reshape(self.n, self.n)), np.float64)
        caps = [self._z_capture(z_true) for _ in range(Z["k"])]
        zs = np.stack([np.where(m, np.nan, z) if m is not None else z for z, m in caps])
        none = np.isnan(zs).all(0)
        zf = np.where(none, z_true, np.nanmedian(np.where(none[None], 0.0, zs), axis=0))
        extent = mdl.stat.extent
        near, far = mdl.vis.map.znear * extent, mdl.vis.map.zfar * extent
        buf = (1.0 - near / np.maximum(zf, 1e-3)) / (1.0 - near / far)           # inverse of get_real_depth_map
        back = np.asarray(get_real_depth_map(self.sim, buf), np.float64)
        assert float(np.abs(back - np.maximum(zf, 1e-3)).max()) < 1e-6, "depth buffer round trip"
        saved = self.depth_noise, self.sensor, self.holes
        self.depth_noise, self.sensor, self.holes = 0.0, 0.0, (none if none.any() else None)
        try:
            out = super().__call__(rgb, buf)
        finally:
            self.depth_noise, self.sensor, self.holes = saved
        self.z_stats["k_unmeasured"].append(float(none.mean()))
        self.z_stats["k_zrel"].append(float(np.median(np.abs(zf[~none] / z_true[~none] - 1))) if (~none).any() else 0.0)
        return out

    def __call__(self, rgb, depth=None):
        if not ACTIVE:
            return super().__call__(rgb, depth)
        if Z["kind"] == "d":
            return self._z_fused(rgb, depth)
        if Z["kind"] == "a":
            imgs = []
            for _ in range(Z["k"]):                                # (no comprehension: zero-argument super)
                imgs.append(super().__call__(rgb, depth))
            CUR.update(warp=self, extra=imgs[1:])
            return imgs[0]
        out = super().__call__(rgb, depth)
        gt, zone = self._z_truth()
        wrong = np.abs(out.astype(np.int16) - gt.astype(np.int16)).max(-1) > 20
        dbg = os.environ.get("R13_DEBUG_DIR")
        if dbg and not self.z_stats["z_frac_r"]:                   # local check only: the zones of the first frame
            from PIL import Image
            vis = (0.4 * gt).astype(np.uint8)
            vis[zone["r"]] = (0.4 * gt[zone["r"]] + [150, 0, 0]).astype(np.uint8)
            vis[zone["o"]] = (0.4 * gt[zone["o"]] + [0, 150, 0]).astype(np.uint8)
            Image.fromarray(np.concatenate([gt, vis, out], 1)).save(os.path.join(dbg, f"{os.getpid()}_{len(os.listdir(dbg))}.png"))
        out = out.copy()
        for z, mask in zone.items():
            self.z_stats["z_frac_" + z].append(float(mask.mean()))
            self.z_stats["z_wrong_" + z].append(float(wrong[mask].mean()) if mask.any() else 0.0)
            if z in Z["zones"]:
                out[mask] = gt[mask]
        return out

    def summary(self):
        s = super().summary()
        for k, v in self.z_stats.items():
            if v:
                s[k] = round(float(np.mean(v)), 5)
        if self.z_stats["k_dis"]:
            s["k_n"] = len(self.z_stats["k_dis"])
        if ACTIVE:
            s["z_mode"] = (f"zones:{Z['zones']}" if Z["zones"] else f"k{Z['k']}{Z['kind']}")
            s["z_info"] = self.z_info
        return s


L.Warp = WarpZ


def prep(img):
    """Same steps as libero_eval.main applies to the corrected view before it is sent."""
    return L.resize_pad(np.ascontiguousarray(img[:, ::-1]), RESIZE)


class RemoteZ(L.Remote):
    def infer(self, req):
        if Z["kind"] != "a":
            return super().infer(req)
        extra = CUR.pop("extra", None)
        assert extra is not None and len(extra) == Z["k"] - 1, "consensus query without fresh captures"
        w = CUR["warp"]
        chunks = [np.asarray(super().infer(req), np.float64)]
        for img in extra:
            r = dict(req)
            r["observation/image"] = prep(img)
            chunks.append(np.asarray(super().infer(r), np.float64))
        c = np.stack(chunks)                                       # K x horizon x dims
        assert c.shape[1] >= REPLAN and c.shape[2] >= 7, c.shape
        k = len(chunks)
        d = [np.linalg.norm(c[i, :REPLAN, :6] - c[j, :REPLAN, :6], axis=1).mean() for i in range(k) for j in range(i + 1, k)]
        w.z_stats["k_dis"].append(float(np.mean(d)))
        sg = np.sign(c[:, :REPLAN, 6])
        w.z_stats["k_grip"].append(float((sg != sg[0]).any()))
        return np.median(c, axis=0)


L.Remote = RemoteZ

if __name__ == "__main__":
    L.main()
