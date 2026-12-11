"""Offline image measurement (no policy): how far is the image the policy receives from the true training view?
Runs the evaluation code itself (libero_eval_n.py chain, unchanged) with a scripted arm motion instead of a policy and
records, at every frame the policy would see, per-pixel differences against the true training-view render.

    python wrongpix.py <dir with libero_eval*.py> --suite S --camera C --mode depth+... --policy dummy ... (libero_eval.py arguments)

Definitions (fixed 2026-12-09 before any of these numbers existed; threshold = the one libero_eval_m.py has used since 12-05):
  d_wrong      share of pixels whose largest channel difference from the true view exceeds 20 (of 255)   [primary]
  d_mad        mean absolute difference / 255
  d_wrong_rob  share of pixels that show the moving robot in the true view AND are wrong
  d_rob        share of pixels that show the moving robot in the true view
  r_*          the same for the uncorrected image (what the policy sees with no correction)
"""
import sys

import numpy as np

sys.path.insert(0, sys.argv.pop(1))
import libero_eval as L       # noqa: E402
import libero_eval_x as LX    # noqa: E402
import libero_eval_n as LN    # noqa: E402,F401

Base = L.Warp
assert Base.__name__ == "WarpN"


class WarpD(Base):
    def __init__(self, env, camera, kind, size, **kw):
        super().__init__(env, camera, kind, size, **kw)
        self._d_on = kind == "depth"
        if self._d_on and not hasattr(self, "_m_geoms"):
            import mujoco
            m = env.sim.model._model
            self._m_cam = camera
            self._m_cid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
            names = [mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, b) or "" for b in range(m.nbody)]
            self._m_geoms = np.array([bool(LX.MOVING.search(names[m.geom_bodyid[g]])) for g in range(m.ngeom)])
            assert self._m_geoms.sum() > 10

    def __call__(self, rgb, depth=None):
        out = super().__call__(rgb, depth)
        if self._d_on:
            gt, rob = self._m_truth()
            for pre, img in (("d", out), ("r", rgb)):
                d = np.abs(img.astype(np.int16) - gt.astype(np.int16))
                wrong = d.max(-1) > 20
                self.stats[pre + "_wrong"].append(float(wrong.mean()))
                self.stats[pre + "_mad"].append(float(d.mean() / 255))
                self.stats[pre + "_wrong_rob"].append(float((wrong & rob).mean()))
            self.stats["d_rob"].append(float(rob.mean()))
        return out


L.Warp = WarpD


class Scripted:
    """Same arm motion in every mode: the sequence depends only on the order of calls within the process."""
    def __init__(self):
        self.rng = np.random.default_rng(20261209)

    def infer(self, obs):
        a = np.zeros(7)
        a[:3] = self.rng.uniform(-0.5, 0.5, 3)
        a[2] -= 0.15                                 # drift towards the table, where the task happens
        a[6] = -1.0
        return np.tile(a, (10, 1))


L.Dummy = Scripted

if __name__ == "__main__":
    L.main()
