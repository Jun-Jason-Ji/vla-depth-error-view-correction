"""Action-deviation measurement (2026-12-09). No new success rates are produced here.

Question: does the change in the policy's own output, caused by the corrected image, predict the success rate of
a (camera, correction) cell? Earlier image-level scalars (pixel error, planar-fill area, share of wrong pixels,
mean absolute difference) did not.

What runs: the evaluation code itself (libero_eval_n.py chain, unchanged). At every frame where the policy is
queried, the simulator also renders the true training view. The policy is queried on
    g   the true training view                         (its actions are the ones executed)
    c   the corrected image of this cell               (not executed)
and, only in the cells `depth` and `depth+rwo`,
    r   the uncorrected image of the displaced camera  (not executed)
    z   the true training view once more with another noise draw (sampling-noise floor; 0 for a deterministic policy)
Wrist image, state and prompt are the same in all queries of a frame. The episode therefore follows the policy's
behaviour at the unmoved camera, and every cell is measured on (nearly) the same states.

With AD_SEED=1 every request carries `ad_seed`; serve_batch_a.py turns it into the flow-matching noise, so g, c and r
of a frame share one noise draw and differ only through the image. Servers that ignore the key (OpenVLA-OFT, which
is deterministic) are unaffected.

Per query (n = --replan, the steps that would be executed):
    dev   mean over the first n steps of the Euclidean norm of the difference in the 6 motion dimensions
    grip  1 if the sign of the gripper command differs at any of the first n steps
Recorded per episode in row["warp"]: a_dev (mean of dev for c), a_p90, a_max, a_grip (share of queries), a_ref
(mean norm of g's motion command), a_n, a_series; r_* for the uncorrected image; z_* for the noise floor.

    python libero_eval_a.py <dir with libero_eval*.py> --suite S --camera C --mode depth+... (libero_eval.py arguments)
"""
import collections
import os
import sys
import zlib

import numpy as np

sys.path.insert(0, sys.argv.pop(1))
import libero_eval as L       # noqa: E402
import libero_eval_x as LX    # noqa: E402
import libero_eval_n as LN    # noqa: E402,F401


def _arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


REPLAN = int(_arg("--replan", 5))
RESIZE = int(_arg("--resize", L.RESIZE))
MODE = _arg("--mode", "base")
EXTRA = MODE in ("depth", "depth+rwo")
SEEDED = os.environ.get("AD_SEED", "0") == "1"
CUR = {}

Base = L.Warp
assert Base.__name__ == "WarpN"
assert MODE.split("+")[0] == "depth" and not ({"blindA", "blindW", "mono", "monoA"} & set(MODE.split("+"))), \
    "action-deviation jobs are depth cells without blind / mono tokens"


class WarpA(Base):
    def __init__(self, env, camera, kind, size, **kw):
        super().__init__(env, camera, kind, size, **kw)
        assert kind == "depth"
        if not hasattr(self, "_m_geoms"):                        # what WarpM._m_truth needs
            import mujoco
            m = env.sim.model._model
            self._m_cam = camera
            self._m_cid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
            names = [mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, b) or "" for b in range(m.nbody)]
            self._m_geoms = np.array([bool(LX.MOVING.search(names[m.geom_bodyid[g]])) for g in range(m.ngeom)])
            assert self._m_geoms.sum() > 10
        self.a_stats = collections.defaultdict(list)

    def __call__(self, rgb, depth=None):
        out = super().__call__(rgb, depth)
        gt, _ = self._m_truth()
        CUR.update(warp=self, gt=gt, raw=rgb, fresh=True)
        return out

    def summary(self):
        s = super().summary()
        a = self.a_stats
        for p in ("a", "r", "z"):
            if a[p + "_dev"]:
                d = np.asarray(a[p + "_dev"])
                s[p + "_dev"] = round(float(d.mean()), 5)
                s[p + "_p90"] = round(float(np.quantile(d, 0.9)), 5)
                s[p + "_max"] = round(float(d.max()), 5)
                s[p + "_grip"] = round(float(np.mean(a[p + "_grip"])), 5)
        if a["a_dev"]:
            s["a_n"] = len(a["a_dev"])
            s["a_ref"] = round(float(np.mean(a["ref"])), 5)
            s["a_series"] = [round(float(v), 4) for v in a["a_dev"]]
            s["a_seeded"] = SEEDED
        return s


L.Warp = WarpA


def prep(img):
    """Same steps as libero_eval.main applies to the corrected view before it is sent."""
    return L.resize_pad(np.ascontiguousarray(img[:, ::-1]), RESIZE)


class RemoteA(L.Remote):
    def _ask(self, req, img, seed):
        r = dict(req)
        r["observation/image"] = img
        if SEEDED:
            r["ad_seed"] = int(seed)
        return np.asarray(super().infer(r), np.float64)

    def infer(self, req):
        assert CUR.pop("fresh", False), "policy queried without a fresh corrected frame"
        w = CUR["warp"]
        seed = zlib.crc32(np.asarray(req["observation/state"], np.float64).tobytes()) + 7919 * len(w.a_stats["a_dev"])
        g = self._ask(req, prep(CUR["gt"]), seed)
        assert g.ndim == 2 and g.shape[0] >= REPLAN and g.shape[1] >= 7, g.shape
        w.a_stats["ref"].append(float(np.linalg.norm(g[:REPLAN, :6], axis=1).mean()))
        todo = [("a", req["observation/image"], seed)]
        if EXTRA:
            todo += [("r", prep(CUR["raw"]), seed), ("z", prep(CUR["gt"]), seed + 1)]
        for p, img, sd in todo:
            x = self._ask(req, img, sd)
            w.a_stats[p + "_dev"].append(float(np.linalg.norm(x[:REPLAN, :6] - g[:REPLAN, :6], axis=1).mean()))
            w.a_stats[p + "_grip"].append(float((np.sign(x[:REPLAN, 6]) != np.sign(g[:REPLAN, 6])).any()))
        return g


L.Remote = RemoteA

if __name__ == "__main__":
    L.main()
