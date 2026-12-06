"""Per-frame time of the forward and the backward warp at the policy resolution (256 x 256), CPU only (2026-12-05).

    python -X utf8 vla_analysis/warp_timing.py

Uses the warp code of the evaluation harness through p4_capture.RealWarp (same forward splat and same backward
routine, growth iterations 12 as in simulation) on a synthetic table scene seen from a camera rotated by 45 degrees.
RealWarp.run calls the backward routine twice (image and coverage probe), so the backward time is the full call
minus one call of the routine. Output: warp_timing.json next to this file.
"""
import json
import platform
import time
from pathlib import Path

import numpy as np

import p4_capture as P

N = 256
P.N = N
P.RealWarp.RW_FILL = 12


def look_at(pos, target=np.zeros(3)):
    f = target - pos
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return pos, np.stack([r, u, -f], 1)                     # columns: camera x, y, z (looking along -z)


def scene_depth(w, pos, rot):
    """Depth along the optical axis of a table plane z = 0 with a few boxes on it."""
    dirs = w.ray @ rot.T
    t = -pos[2] / np.where(np.abs(dirs[..., 2]) < 1e-9, -1e-9, dirs[..., 2])
    t = np.where(t > 0, t, 3.0)
    z = np.clip(t, 0.2, 3.0)
    rng = np.random.default_rng(0)
    for _ in range(6):
        y0, x0 = rng.integers(40, N - 60, 2)
        z[y0:y0 + 30, x0:x0 + 30] -= 0.08
    return z


def main():
    f = 0.9 * N
    nom = look_at(np.array([0.0, -0.9, 0.7]))
    a = np.deg2rad(45)
    sh = look_at(np.array([0.9 * np.sin(a), -0.9 * np.cos(a), 0.7]))
    rng = np.random.default_rng(1)
    rgb = rng.integers(0, 255, (N, N, 3), dtype=np.uint8)
    res = {}
    for name, rob in (("forward", ""), ("backward_full_call", "rwo")):
        w = P.RealWarp(f, N / 2 - 0.5, nom, sh, rob)
        z = scene_depth(w, *sh)
        for _ in range(5):
            w.run(rgb, z)
        ts = []
        for _ in range(100):
            t0 = time.perf_counter()
            w.run(rgb, z)
            ts.append((time.perf_counter() - t0) * 1e3)
        res[name] = float(np.median(ts))
    res["backward"] = res["backward_full_call"] / 2          # two identical routine calls dominate the full call
    res.update(resolution=N, cpu=platform.processor(), threads_note="numpy / OpenCV defaults", repeats=100, statistic="median ms per frame")
    (Path(__file__).with_name("warp_timing.json")).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(res)


if __name__ == "__main__":
    main()
