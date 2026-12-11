"""serve_batch.py with a per-request noise seed (2026-12-09, for libero_eval_a.py). serve_batch.py is not modified.

A request may carry `ad_seed` (an integer). Requests with the same seed get the same flow-matching noise, so two
requests that differ only in the image differ in the returned actions only because of the image. A request without
the key gets a fresh random draw. The noise is always passed explicitly, also during warm-up, so every batch size
is compiled once in the form that is used later.

    python serve_batch_a.py <dir with serve_batch.py> --port 8965 --max-batch 16 --env LIBERO
"""
import sys

import numpy as np

sys.path.insert(0, sys.argv.pop(1))
import serve_batch as S  # noqa: E402

_infer, _sample = S.Batcher.infer, S.Batcher._sample_jax
_fresh = np.random.default_rng()


def _shape(policy):
    m = policy._model
    return int(m.action_horizon), int(m.action_dim)


def infer(self, obs_list, noise=None):
    seeds = [o.pop("ad_seed", None) if isinstance(o, dict) else None for o in obs_list]
    if noise is None:
        shape = _shape(self.policy)
        noise = np.stack([(_fresh if s is None else np.random.default_rng([20261209, int(s) % (1 << 62)]))
                          .standard_normal(shape).astype(np.float32) for s in seeds])
    return _infer(self, obs_list, noise)


def sample(self, inputs, noise=None):
    if noise is None:                                             # direct callers (none today): still the noise form
        n = int(np.asarray(inputs["state"]).shape[0])
        noise = _fresh.standard_normal((n, *_shape(self.policy))).astype(np.float32)
    return _sample(self, inputs, noise)


S.Batcher.infer = infer
S.Batcher._sample_jax = sample

if __name__ == "__main__":
    S.main()
