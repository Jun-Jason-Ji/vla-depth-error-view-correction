"""Round 12 (2026-12-08, after an independent review): does the forward warp's sensitivity to scattered depth error
come from the direction of sampling or from the way its holes are filled? Extends libero_eval_m.py without touching
it, libero_eval_x.py or libero_eval.py. Same command line as libero_eval.py.

New --mode tokens (forward warp only: depth, with exact depth or any depth-error token such as dnK or snK):
  xinp   the pixels the forward warp leaves to the planar fill are inpainted instead (Telea, radius 3): the usual
         hole filling of depth-image-based rendering
  xbf    those pixels take the colour the backward warp (rwo) gives them, computed from the same depth and the same
         noise draw; all transferred pixels stay as the forward warp splatted them. Same fill as the backward warp,
         forward transfer: separates the direction of sampling from the fill
  xoga   area-matched control for round 11's oracle fill (xog): the true training-view colour goes to as many
         randomly chosen TRANSFERRED pixels as there are holes; the holes keep the planar fill

Tokens of earlier rounds still work through this file (xmsK / xmcK of round 11, snK of round 9, ...), so one pool
script runs the whole round-12 plan.

How the hole mask is obtained without re-implementing the warp: the forward warp is first run on an all-white image
with the planar map switched off, so the only black pixels of the result are those it leaves to the fill. The random
generator, the frame-to-frame noise state and the statistics are then put back, and the real call runs on the same
draws. The mask is checked against the warp's own plane_frac at every frame.
"""
import sys

import numpy as np

import libero_eval as L
import libero_eval_x as LX
import libero_eval_m as LM

N = dict(fill=None, area=False)
for i, tok in enumerate(sys.argv):
    if tok == "--mode" and i + 1 < len(sys.argv):
        for t in sys.argv[i + 1].split("+"):
            if t in ("xinp", "xbf"):
                assert N["fill"] is None, "one of xinp / xbf"
                N["fill"] = {"xinp": "inpaint", "xbf": "backward"}[t]
                L.DEPTH_OPTS.add(t)
            elif t == "xoga":
                N["area"] = True
                L.DEPTH_OPTS.add(t)
ACTIVE = N["fill"] is not None or N["area"]
BASE = LX.WarpX.__mro__[1]      # the original libero_eval.Warp (L.Warp itself is replaced below and by libero_eval_m)
assert BASE.__name__ == "Warp" and BASE.__module__ == "libero_eval"
assert not (N["fill"] is not None and N["area"]), "one round-12 token at a time"


class WarpN(LM.WarpM):
    def __init__(self, env, camera, kind, size, **kw):
        super().__init__(env, camera, kind, size, **kw)
        if not ACTIVE:
            return
        assert kind == "depth" and not LX.X["rob"] and not LM.ACTIVE, "round-12 tokens go with depth, without xrob or round-11 tokens"
        assert not self.robust and self.mono is None, "round-12 tokens: forward warp with rendered depth only"
        if N["area"]:
            import mujoco
            m = env.sim.model._model
            self._m_cam = camera                                   # what WarpM._m_truth needs
            self._m_cid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
            names = [mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, b) or "" for b in range(m.nbody)]
            self._m_geoms = np.array([bool(LX.MOVING.search(names[m.geom_bodyid[g]])) for g in range(m.ngeom)])
            assert self._m_geoms.sum() > 10, "no moving robot geoms found"
            # own random stream, seeded from the warp's generator without advancing it (the depth noise must stay
            # the draw of the reference cell depth+dnK)
            s = self.rng.bit_generator.state["state"]["state"]
            self._n_rng = np.random.default_rng([12, int(s) % (1 << 62)])

    # ---- state of everything a forward-warp call changes
    def _n_save(self):
        return self.rng.bit_generator.state, self._sn_prev, {k: len(v) for k, v in self.stats.items()}

    def _n_restore(self, st):
        self.rng.bit_generator.state = st[0]
        self._sn_prev = st[1]
        for k in list(self.stats):
            del self.stats[k][st[2].get(k, 0):]

    def _n_holes(self, rgb, depth):
        """Pixels the forward warp leaves to the planar fill, for the draws the next call will use."""
        st = self._n_save()
        mx, my = self.map_x, self.map_y
        self.map_x, self.map_y = np.full_like(mx, -10), np.full_like(my, -10)
        try:
            probe = BASE.__call__(self, np.full_like(rgb, 255), depth)
        finally:
            self.map_x, self.map_y = mx, my
            self._n_restore(st)
        return probe.max(-1) == 0

    def _n_backward(self, rgb, depth):
        """The backward warp (rwo) on the draws the next call will use."""
        st = self._n_save()
        self.robust = "rwo"
        try:
            return BASE.__call__(self, rgb, depth)
        finally:
            self.robust = False
            self._n_restore(st)

    def __call__(self, rgb, depth=None):
        if not ACTIVE:
            return super().__call__(rgb, depth)
        import cv2
        hole = self._n_holes(rgb, depth)
        back = self._n_backward(rgb, depth) if N["fill"] == "backward" else None
        out = BASE.__call__(self, rgb, depth)                    # the forward warp itself, statistics recorded
        assert abs(float(hole.mean()) - self.stats["plane_frac"][-1]) < 1e-12, "hole mask does not match the forward warp"
        self.stats["n_hole_frac"].append(float(hole.mean()))
        out = out.copy()
        if N["fill"] == "inpaint":
            if hole.any():
                out = cv2.inpaint(out, hole.astype(np.uint8), 3, cv2.INPAINT_TELEA)
        elif N["fill"] == "backward":
            out[hole] = back[hole]
        else:                                                      # xoga
            gt, _ = self._m_truth()
            idx = np.flatnonzero(~hole)
            k = min(int(hole.sum()), idx.size)
            sel = np.zeros(hole.size, bool)
            if k:
                sel[self._n_rng.choice(idx, size=k, replace=False)] = True
            sel = sel.reshape(hole.shape)
            self.stats["n_area_frac"].append(float(sel.mean()))
            out[sel] = gt[sel]
        return out

    def summary(self):
        s = super().summary()
        for k in ("n_hole_frac", "n_area_frac"):
            if self.stats.get(k):
                s[k] = round(float(np.mean(self.stats[k])), 4)
        if ACTIVE:
            s["n_mode"] = N["fill"] or "area"
        return s


L.Warp = WarpN

if __name__ == "__main__":
    L.main()
