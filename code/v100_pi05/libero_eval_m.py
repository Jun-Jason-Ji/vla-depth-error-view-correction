"""Round 11 (2026-12-05, after a mock review): controlled test of the mechanism. Extends libero_eval_x.py without
touching it or libero_eval.py. Same command line as libero_eval.py.

The simulator can render the true training view at every step. That allows two controlled comparisons.

A. Same missing mask, different fill (forward warp; exact depth or per-pixel noise dnK):
  xog    every pixel that the forward warp leaves to the planar fill gets the true training-view colour instead
  xogr   only those of them that show the moving robot in the true view
  xogb   only those of them that do not
B. Controlled missing area and fragmentation on an otherwise perfect image (the true training view):
  xgt      the true training view, nothing removed (sanity: should behave like the unmoved camera)
  xmsK     K per cent of the pixels, scattered (drawn independently every frame), replaced by the planar fill
  xmcK     K per cent of the pixels as one vertical band (position drawn once per episode), replaced by the planar fill

All tokens go with --mode depth[+dnK]+<token>. The forward warp itself still runs, so its statistics are recorded.
The hole mask of the forward warp is recomputed here from the same depth and the same noise draw (twin random
generator) and checked against the warp's own plane_frac at every frame.
"""
import re
import sys

import numpy as np

import libero_eval as L
import libero_eval_x as LX

M = dict(og=None, gt=False, mask=None)
for i, tok in enumerate(sys.argv):
    if tok == "--mode" and i + 1 < len(sys.argv):
        for t in sys.argv[i + 1].split("+"):
            if t in ("xog", "xogr", "xogb"):
                M["og"] = {"xog": "all", "xogr": "robot", "xogb": "background"}[t]
                L.DEPTH_OPTS.add(t)
            elif t == "xgt":
                M["gt"] = True
                L.DEPTH_OPTS.add(t)
            else:
                m = re.fullmatch(r"xm(s|c)(\d+)", t)
                if m:
                    M["mask"] = (m.group(1), int(m.group(2)))
                    L.DEPTH_OPTS.add(t)
ACTIVE = M["og"] is not None or M["gt"] or M["mask"] is not None
assert sum([M["og"] is not None, M["gt"], M["mask"] is not None]) <= 1, "one round-11 token at a time"


class WarpM(LX.WarpX):
    def __init__(self, env, camera, kind, size, **kw):
        super().__init__(env, camera, kind, size, **kw)
        if not ACTIVE:
            return
        import mujoco
        assert kind == "depth" and not LX.X["rob"], "round-11 tokens go with depth, without xrob"
        assert not self.robust and self.mono is None and self.smooth is None and self.scale == 1.0 and self.sensor == 0 \
            and not self.median and self.holes is None, "round-11 tokens: forward warp with exact depth or dnK only"
        m = env.sim.model._model
        self._m_cam = camera
        self._m_cid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
        names = [mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, b) or "" for b in range(m.nbody)]
        self._m_geoms = np.array([bool(LX.MOVING.search(names[m.geom_bodyid[g]])) for g in range(m.ngeom)])
        assert self._m_geoms.sum() > 10, "no moving robot geoms found"
        self._m_band = None
        if M["mask"] is not None:                                  # own random stream; these modes have no depth noise
            assert self.depth_noise == 0
            self._m_rng = np.random.default_rng([int(self.rng.integers(1 << 62)), 11])
            if M["mask"][0] == "c":
                w = int(round(M["mask"][1] / 100.0 * self.n))
                x0 = int(self._m_rng.integers(0, self.n - w + 1))
                self._m_band = np.zeros((self.n, self.n), bool)
                self._m_band[:, x0:x0 + w] = True

    def _m_truth(self):
        """True training-view image and the mask of the moving robot in it."""
        import mujoco
        m = self.sim.model._model
        cid = self._m_cid
        p_s, q_s = m.cam_pos[cid].copy(), m.cam_quat[cid].copy()
        pn, rn = self._m_cam.nominal
        q = np.zeros(4)
        mujoco.mju_mat2Quat(q, np.ascontiguousarray(rn).reshape(-1))
        m.cam_pos[cid], m.cam_quat[cid] = pn, q
        self.sim.forward()
        try:
            gt = np.ascontiguousarray(self.sim.render(camera_name="agentview", width=self.n, height=self.n)[::-1])
            seg = np.asarray(self.sim.render(camera_name="agentview", width=self.n, height=self.n, segmentation=True))[::-1]
        finally:
            m.cam_pos[cid], m.cam_quat[cid] = p_s, q_s
            self.sim.forward()
        ids, typ = seg[..., 1], seg[..., 0]
        rob = (typ == int(mujoco.mjtObj.mjOBJ_GEOM)) & (ids >= 0) & self._m_geoms[np.clip(ids, 0, len(self._m_geoms) - 1)]
        return gt, rob

    def _m_holes(self, depth, twin):
        """The pixels the forward warp leaves to the planar fill: same steps as libero_eval.Warp.__call__."""
        import cv2
        from robosuite.utils.camera_utils import get_real_depth_map
        z = np.asarray(get_real_depth_map(self.sim, depth.reshape(self.n, self.n)), np.float64).copy()
        if self.depth_noise > 0:
            z = z * (1 + self.depth_noise * twin.standard_normal(z.shape))
        z = np.maximum(z, 1e-3)
        pts = self.ps + (self.ray * z[..., None]) @ self.rs.T
        x, y, ok = self._project(pts, self.pn, self.rn)
        xi, yi = np.rint(x).astype(int), np.rint(y).astype(int)
        ok &= (xi >= 0) & (xi < self.n) & (yi >= 0) & (yi < self.n)
        hit = np.zeros((self.n, self.n), np.uint8)
        hit[yi[ok], xi[ok]] = 1
        cnt = cv2.blur(hit.astype(np.float32), (3, 3))
        crack = (hit == 0) & (cnt > 5.5 / 9)
        return (hit == 0) & ~crack

    def __call__(self, rgb, depth=None):
        if not ACTIVE:
            return super().__call__(rgb, depth)
        import cv2
        twin = np.random.Generator(type(self.rng.bit_generator)())
        twin.bit_generator.state = self.rng.bit_generator.state
        out = super().__call__(rgb, depth)
        gt, rob = self._m_truth()
        if M["gt"]:
            return gt
        if M["og"] is not None:
            hole = self._m_holes(depth, twin)
            assert abs(float(hole.mean()) - self.stats["plane_frac"][-1]) < 1e-12, "hole mask does not match the forward warp"
            sel = hole if M["og"] == "all" else (hole & rob if M["og"] == "robot" else hole & ~rob)
            self.stats["m_hole_frac"].append(float(hole.mean()))
            self.stats["m_hole_robot_frac"].append(float((hole & rob).mean()))
            self.stats["m_filled_frac"].append(float(sel.mean()))
            out = out.copy()
            out[sel] = gt[sel]
            return out
        plane = cv2.remap(rgb, self.map_x, self.map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        mask = self._m_band if self._m_band is not None else (self._m_rng.random((self.n, self.n)) < M["mask"][1] / 100.0)
        self.stats["m_mask_frac"].append(float(mask.mean()))
        self.stats["m_mask_robot_frac"].append(float((mask & rob).mean()))
        diff = np.abs(plane.astype(np.int16) - gt.astype(np.int16)).max(-1) > 20
        self.stats["m_mask_wrong_frac"].append(float((mask & diff).mean()))     # masked pixels whose fill is visibly wrong
        img = gt.copy()
        img[mask] = plane[mask]
        return img

    def summary(self):
        s = super().summary()
        for k in ("m_hole_frac", "m_hole_robot_frac", "m_filled_frac", "m_mask_frac", "m_mask_robot_frac", "m_mask_wrong_frac"):
            if self.stats.get(k):
                s[k] = round(float(np.mean(self.stats[k])), 4)
        return s


L.Warp = WarpM

if __name__ == "__main__":
    L.main()
