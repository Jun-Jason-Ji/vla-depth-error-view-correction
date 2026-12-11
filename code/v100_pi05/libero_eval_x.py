"""Round 10 (2026-12-04, exploratory, after the audit): extensions to libero_eval.py without touching that file
(it is hashed in the sealed plans of rounds 8 and 9). Same command line as libero_eval.py.

New --mode tokens (only together with depth):
  xfN    backward warp: N growth iterations instead of 12            (e.g. xf6, xf24)
  xoN    backward warp: occlusion margin N/10 percent instead of 3%  (e.g. xo15 = 1.5%, xo60 = 6%)
  xrob   robot layer: after the warp, the moving robot links are drawn as the training camera sees them
         (rendered by the simulator from the current joint state: an upper bound on a kinematic render)
New --camera spelling:
  lpv_H_V_S_R_E   LIBERO-Plus camera variant "<task>_view_H_V_S_R_E_initstate_0": the transform of
                  LIBERO-plus/libero/libero/envs/problems/*.py::_setup_camera applied to the nominal agentview pose
                  (horizontal orbit H deg, vertical orbit V deg, distance scale S/100, then rotation of the
                  viewing direction about z by R deg and about y by E deg; values rounded to 4 decimals as there).
"""
import re
import sys

import numpy as np

import libero_eval as L

X = dict(fill=None, occ=None, rob=False)
for i, tok in enumerate(sys.argv):
    if tok == "--mode" and i + 1 < len(sys.argv):
        for t in sys.argv[i + 1].split("+"):
            m = re.fullmatch(r"x(f|o)(\d+)", t)
            if m:
                X["fill" if m.group(1) == "f" else "occ"] = int(m.group(2))
                L.DEPTH_OPTS.add(t)
            elif t == "xrob":
                X["rob"] = True
                L.DEPTH_OPTS.add(t)

MOVING = re.compile(r"robot0_link[1-7]$|robot0_right_hand$|gripper0_")     # not link0 / base / mount


class WarpX(L.Warp):
    def __init__(self, env, camera, kind, size, **kw):
        super().__init__(env, camera, kind, size, **kw)
        if X["fill"] is not None:
            self.RW_FILL = X["fill"]
        if X["occ"] is not None:
            self.RW_OCC = X["occ"] / 1000.0
        self._x_cam = camera
        if X["rob"]:
            import mujoco
            m = env.sim.model._model
            self._x_cid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
            names = [mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, b) or "" for b in range(m.nbody)]
            self._x_geoms = np.array([bool(MOVING.search(names[m.geom_bodyid[g]])) for g in range(m.ngeom)])
            assert self._x_geoms.sum() > 10, "no moving robot geoms found"

    def __call__(self, rgb, depth=None):
        out = super().__call__(rgb, depth)
        if not X["rob"]:
            return out
        import mujoco
        m = self.sim.model._model
        cid = self._x_cid
        p_s, q_s = m.cam_pos[cid].copy(), m.cam_quat[cid].copy()
        pn, rn = self._x_cam.nominal
        q = np.zeros(4)
        mujoco.mju_mat2Quat(q, np.ascontiguousarray(rn).reshape(-1))
        m.cam_pos[cid], m.cam_quat[cid] = pn, q
        self.sim.forward()
        try:
            gt = np.ascontiguousarray(self.sim.render(camera_name="agentview", width=self.n, height=self.n)[::-1])
            seg = np.asarray(self.sim.render(camera_name="agentview", width=self.n, height=self.n,
                                             segmentation=True))[::-1]
        finally:
            m.cam_pos[cid], m.cam_quat[cid] = p_s, q_s
            self.sim.forward()
        ids, typ = seg[..., 1], seg[..., 0]                    # robosuite: [..., 0] object type, [..., 1] object id
        mask = (typ == int(mujoco.mjtObj.mjOBJ_GEOM)) & (ids >= 0) & self._x_geoms[np.clip(ids, 0, len(self._x_geoms) - 1)]
        self.stats["x_rob_frac"].append(float(mask.mean()))
        out = out.copy()
        out[mask] = gt[mask]
        return out

    def summary(self):
        s = super().summary()
        if self.stats.get("x_rob_frac"):
            s["x_rob_frac"] = round(float(np.mean(self.stats["x_rob_frac"])), 4)
        if X["fill"] is not None or X["occ"] is not None:
            s["x_rw_fill"], s["x_rw_occ"] = int(self.RW_FILL), float(self.RW_OCC)
        return s


# ---- LIBERO-Plus camera variants -------------------------------------------------------------------------------
PIVOT = np.array([0.0, 0.0, 0.8])


def _rot(axis, deg):
    return L._axis_rot(axis, deg)


def lp_pose(pos, rot, h, v, s, r, e):
    """pos (3,), rot (3,3) columns right/up/back of the nominal camera -> displaced (pos, rot), as LIBERO-Plus does."""
    def rnd_rot(R):                                            # they round the quaternion to 4 decimals
        import mujoco
        q = np.zeros(4)
        mujoco.mju_mat2Quat(q, np.ascontiguousarray(R).reshape(-1))
        q = np.round(q, 4)
        q = q / np.linalg.norm(q)
        out = np.zeros(9)
        mujoco.mju_quat2Mat(out, q)
        return out.reshape(3, 3)

    pos, rot = np.asarray(pos, float), np.asarray(rot, float)
    if int(v) != 0:                                            # rotate_around_y: rotvec = -deg about +y, about PIVOT
        Ry = _rot([0, 1, 0], -float(v))
        pos, rot = np.round(Ry @ (pos - PIVOT) + PIVOT, 4), rnd_rot(Ry @ rot)
    Rz = _rot([0, 0, 1], float(h))                             # rotate_around_z about the origin (also when h == 0)
    pos, rot = np.round(Rz @ pos, 4), rnd_rot(Rz @ rot)
    if float(s) != 100:
        pos = np.round(PIVOT + (pos - PIVOT) * (float(s) / 100.0), 4)
    if int(r) != 0:
        rot = rnd_rot(_rot([0, 0, 1], float(r)) @ rot)
    if int(e) != 0:
        rot = rnd_rot(_rot([0, 1, 0], -float(e)) @ rot)
    return pos, rot


_parse0 = L.parse_camera


def parse_camera(spec):
    m = re.fullmatch(r"lpv_(\d+)_(\d+)_(\d+)_(\d+)_(\d+)", spec)
    if m:
        return {"lp": tuple(int(x) for x in m.groups())}
    return _parse0(spec)


class CameraX(L.Camera):
    def apply(self, env):
        if "lp" not in self.params:
            return super().apply(env)
        import mujoco
        m = env.sim.model._model
        cid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
        assert cid >= 0 and m.cam_bodyid[cid] == 0
        pos = m.cam_pos[cid].copy()
        rot = np.zeros(9)
        mujoco.mju_quat2Mat(rot, m.cam_quat[cid])
        rot = rot.reshape(3, 3)
        self.fovy = float(m.cam_fovy[cid])
        self.nominal = (pos, rot)
        new_pos, new_rot = lp_pose(pos, rot, *self.params["lp"])
        quat = np.zeros(4)
        mujoco.mju_mat2Quat(quat, np.ascontiguousarray(new_rot).reshape(-1))
        self.current = (new_pos, new_rot)
        m.cam_pos[cid] = new_pos
        m.cam_quat[cid] = quat
        env.sim.forward()
        return {"nominal_pos": pos.tolist(), "pos": new_pos.tolist(), "quat": quat.tolist(), "lp": list(self.params["lp"]),
                "moved_m": float(np.linalg.norm(new_pos - pos))}


L.Warp, L.Camera, L.parse_camera = WarpX, CameraX, parse_camera

if __name__ == "__main__":
    L.main()
