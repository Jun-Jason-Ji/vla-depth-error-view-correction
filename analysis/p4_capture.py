"""P4: image-level check of the two warps on real LiDAR depth (iPhone, Stray Scanner export), no robot motion, no policy.

    python -I -X utf8 vla_analysis/p4_capture.py <capture dir with scans/ and record_utf8.csv> [--out DIR]

Per scene, view A is the training view; views B-E are displaced. Camera poses come from a ChArUco board
(7x5 squares of 55 mm, 41 mm markers, DICT_5X5_100) lying on the table. Each displaced colour frame is warped into
view A with the forward warp and with the backward warp of the paper and compared with the real frame of view A.

Warp code: RealWarp subclasses libero_eval.Warp. The backward warp is the inherited `_robust` (unchanged); the forward
splat is the block of Warp.__call__ copied verbatim (that method cannot be called without the simulator).
Images are the central 192x192 crop of the 256x192 depth grid; the growth iterations are scaled from 12 at 256 px to 9.
"""
import collections
import csv
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "UR5真机实验包/code/v100_r7/ur5_vla_v100_r7/v100"))
import libero_eval as L  # noqa: E402

N = 192
SQ, MK = 0.055, 0.041
BOARD = cv2.aruco.CharucoBoard((7, 5), SQ, MK, cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_100))
DET = cv2.aruco.CharucoDetector(BOARD)
VIEWS = "ABCDE"


class RealWarp(L.Warp):
    RW_FILL = 9

    def __init__(self, f, cy, nominal, shifted, robust):
        self.kind, self.n = "depth", N
        (self.pn, self.rn), (self.ps, self.rs) = nominal, shifted
        self.robust, self.ref = robust, None
        self.stats = collections.defaultdict(list)
        self.f, self.c, self.cy = f, N / 2 - 0.5, cy
        v, u = np.mgrid[0:N, 0:N].astype(float)
        self.ray = np.stack([(u - self.c) / f, -(v - cy) / f, -np.ones_like(u)], -1)
        dirs = self.ray @ self.rn.T                                   # plane fill: board plane z = 0
        dz = np.where(np.abs(dirs[..., 2]) < 1e-9, 1e-9, dirs[..., 2])
        dist = (0.0 - self.pn[2]) / dz
        dist = np.where(dist > 0, dist, 1e3)
        mx, my, ok = self._project(self.pn + dirs * dist[..., None], self.ps, self.rs)
        self.map_x, self.map_y = np.where(ok, mx, -10).astype(np.float32), np.where(ok, my, -10).astype(np.float32)

    def _project(self, pts, pos, rot):
        pc = (pts - pos) @ rot
        depth = -pc[..., 2]
        safe = np.where(depth > 1e-6, depth, 1.0)
        return self.c + self.f * pc[..., 0] / safe, self.cy - self.f * pc[..., 1] / safe, depth > 1e-6

    def run(self, rgb, z, holes=None):
        """Returns (image, mask of pixels that received transferred content)."""
        out = cv2.remap(rgb, self.map_x, self.map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        z = np.maximum(z.astype(np.float64), 1e-3)
        pts = self.ps + (self.ray * z[..., None]) @ self.rs.T
        x, y, ok = self._project(pts, self.pn, self.rn)
        zn = -((pts - self.pn) @ self.rn)[..., 2]
        xi, yi = np.rint(x).astype(int), np.rint(y).astype(int)
        ok &= (xi >= 0) & (xi < self.n) & (yi >= 0) & (yi < self.n)
        if holes is not None:
            ok &= ~holes
        if self.robust:
            img = self._robust(rgb, z, out, xi, yi, zn, ok)
            probe = self._robust(np.full_like(rgb, 255), z, np.zeros_like(out), xi, yi, zn, ok)
            for k in ("hit_frac", "crack_frac", "plane_frac", "occ_frac"):
                if len(self.stats[k]) > 1:
                    self.stats[k].pop()
            return img, probe[..., 0] > 127
        # ---- forward splat: copied from libero_eval.Warp.__call__ ----
        order = np.argsort(-zn[ok])
        img = np.zeros_like(rgb)
        hit = np.zeros((self.n, self.n), np.uint8)
        img[yi[ok][order], xi[ok][order]] = rgb[ok][order]
        hit[yi[ok], xi[ok]] = 1
        k = (3, 3)
        cnt = cv2.blur(hit.astype(np.float32), k)
        avg = cv2.blur(img.astype(np.float32), k) / np.maximum(cnt, 1e-6)[..., None]
        crack = (hit == 0) & (cnt > 5.5 / 9)
        img[crack] = np.clip(avg[crack], 0, 255).astype(np.uint8)
        hole = (hit == 0) & ~crack
        img[hole] = out[hole]
        self.stats["hit_frac"].append(float(hit.mean()))
        self.stats["crack_frac"].append(float(crack.mean()))
        self.stats["plane_frac"].append(float(hole.mean()))
        return img, ~hole


def load_scan(d):
    K = np.loadtxt(d / "camera_matrix.csv", delimiter=",")
    files = sorted((d / "depth").glob("*.png"))
    Z = np.stack([cv2.imread(str(p), cv2.IMREAD_UNCHANGED) for p in files]).astype(np.float32) / 1000.0
    C = np.stack([cv2.imread(str(d / "confidence" / p.name), cv2.IMREAD_UNCHANGED) for p in files])
    cap = cv2.VideoCapture(str(d / "rgb.mp4"))
    nf = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frames = {}
    for i in sorted({int(round(q * (nf - 1))) for q in (0.3, 0.4, 0.5, 0.6, 0.7)}):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, fr = cap.read()
        if ok:
            frames[i] = fr
    cap.release()
    return dict(K=K, Z=Z, C=C, frames=frames, nf=nf)


def board_pose(s):
    """Best ChArUco pose over the sampled frames: (R, t) with X_cam = R X_board + t (OpenCV axes), plus quality."""
    best = None
    for i, fr in s["frames"].items():
        cc, ci, _, _ = DET.detectBoard(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY))
        if ci is None or len(ci) < 8:
            continue
        obj, img = BOARD.matchImagePoints(cc, ci)
        ok, rv, tv = cv2.solvePnP(obj, img, s["K"], None, flags=cv2.SOLVEPNP_ITERATIVE)
        if not ok:
            continue
        pr, _ = cv2.projectPoints(obj, rv, tv, s["K"], None)
        err = float(np.sqrt(((pr.reshape(-1, 2) - img.reshape(-1, 2)) ** 2).sum(-1)).mean())
        if best is None or (len(ci), -err) > (best["corners"], -best["reproj_px"]):
            best = dict(R=cv2.Rodrigues(rv)[0], t=tv.reshape(3), corners=int(len(ci)), reproj_px=err, frame=i, obj=obj, img=img)
    return best


def gl_pose(R, t):
    """OpenCV extrinsics -> (position, rotation with columns right/up/back) in the board frame."""
    return -R.T @ t, R.T @ np.diag([1.0, -1.0, -1.0])


def crop(a):
    x0 = (a.shape[1] - N) // 2
    return np.ascontiguousarray(a[:, x0:x0 + N])


def small_rgb(fr):
    return crop(cv2.cvtColor(cv2.resize(fr, (256, 192), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))


def hf(img):
    g = img.astype(np.float32).mean(-1)
    return float(np.abs(g - cv2.GaussianBlur(g, (0, 0), 1.0)).mean())


def mae(a, b, m=None):
    e = np.abs(a.astype(np.float32) - b.astype(np.float32)).mean(-1)
    return float(e.mean() if m is None else e[m].mean()) if (m is None or m.any()) else None


def gain(img, ref, m):
    """Per-channel exposure match on the region m (clips are auto-exposed separately)."""
    if m.sum() < 100:
        return img
    g = np.median(ref[m].astype(np.float32), 0) / np.maximum(np.median(img[m].astype(np.float32), 0), 1.0)
    return np.clip(img.astype(np.float32) * g, 0, 255).astype(np.uint8)


def device_stats(s, P, scale=1.0):
    """Depth error of the device on this static clip: temporal noise against distance, board-plane residual."""
    Z, C = s["Z"], s["C"]
    zm, sd = np.median(Z, 0), Z.std(0)
    good = (C.min(0) == 2) & (zm > 0.3) & (zm < 3.0)
    model = L.Warp.SN_A + L.Warp.SN_B * (zm - L.Warp.SN_Z0) ** 2
    k_t = float((sd[good] * model[good]).sum() / (model[good] ** 2).sum()) if good.sum() > 50 else None
    # board-plane residual: LiDAR points inside the board outline, expressed in the board frame, should have z = 0
    R, t, K = P["R"], P["t"], s["K"] * (256 / 1920.0)
    K[2, 2] = 1.0
    v, u = np.mgrid[0:192, 0:256].astype(np.float64)
    ray = np.stack([(u - K[0, 2]) / K[0, 0], (v - K[1, 2]) / K[1, 1], np.ones_like(u)], -1)
    pb = (ray * zm[..., None] - t) @ R                              # board coordinates
    sq = SQ * scale
    inb = (pb[..., 0] > 0.02) & (pb[..., 0] < 7 * sq - 0.02) & (pb[..., 1] > 0.02) & (pb[..., 1] < 5 * sq - 0.02) & (np.abs(pb[..., 2]) < 0.05)
    res = pb[..., 2][inb]
    zb = float(np.median(zm[inb])) if inb.sum() > 20 else None
    # print-size check: PnP depth of the board centre (assumes 55 mm squares) against LiDAR depth there
    cen = R @ np.array([3.5 * sq, 2.5 * sq, 0.0]) + t
    uu, vv = int(round(K[0, 0] * cen[0] / cen[2] + K[0, 2])), int(round(K[1, 1] * cen[1] / cen[2] + K[1, 2]))
    lidar = float(zm[vv, uu]) if 0 <= uu < 256 and 0 <= vv < 192 else None
    zf = Z[len(Z) // 2]
    k3 = np.ones((3, 3), np.uint8)
    edge = (cv2.dilate(zf, k3) - cv2.erode(zf, k3)) > (L.Warp.SN_EDGE + 0.03 * zf)
    cf = C[len(C) // 2]
    return dict(k_temporal=k_t, temporal_sd_mm_median=float(1000 * np.median(sd[good])) if good.any() else None,
                board_n=int(inb.sum()), board_bias_mm=float(1000 * np.median(res)) if res.size else None,
                board_rms_mm=float(1000 * np.sqrt((res ** 2).mean())) if res.size else None, board_depth_m=zb,
                board_model_sigma_mm=float(1000 * (L.Warp.SN_A + L.Warp.SN_B * (zb - L.Warp.SN_Z0) ** 2)) if zb else None,
                print_ratio=(lidar / float(cen[2])) if lidar else None,
                missing_frac=float((zf <= 0).mean()), edge_frac=float(edge.mean()),
                conf_frac=[float((cf == i).mean()) for i in range(3)], conf0_on_edges=float((cf[edge] == 0).mean()) if edge.any() else None)


def lidar_ratio(s, P):
    """LiDAR depth at the inner board corners / depth of those corners from the board pose (55 mm assumed)."""
    zm = np.median(s["Z"], 0)
    pc = P["obj"].reshape(-1, 3) @ P["R"].T + P["t"]
    uv = P["img"].reshape(-1, 2) * (256 / 1920.0)
    r = [zm[int(round(v)), int(round(u))] / z for (u, v), z in zip(uv, pc[:, 2]) if 0 <= round(u) < 256 and 0 <= round(v) < 192]
    return float(np.median(r))


def main(root, out, scale=None):
    rows = [r for r in csv.reader((root / "record_utf8.csv").open(encoding="utf-8")) if len(r) > 3 and r[0].strip().isdigit()]
    scans, res, dev, imgs = {}, [], [], {}
    for sc, vw, _, name, *_ in rows:
        d = root / "scans" / name / name
        s = load_scan(d)
        P = board_pose(s)
        scans[(int(sc), vw)] = (s, P, name)
        if P:
            P["ratio"] = lidar_ratio(s, P)
        print(sc, vw, name, "frames", len(s["Z"]), "board", (P or {}).get("corners"), "reproj", round((P or {}).get("reproj_px", -1), 2), flush=True)
    ratios = [P["ratio"] for _, P, _ in scans.values() if P]
    auto = float(np.median(ratios))
    scale = auto if scale is None else scale
    print("LiDAR / board-pose depth ratio: median %.4f, range %.4f-%.4f; board scale used: %.4f" % (auto, min(ratios), max(ratios), scale))
    for (sc, vw), (s, P, name) in scans.items():
        if P:
            P["t"] = P["t"] * scale                                  # squares are scale x 55 mm
            dev.append(dict(scene=sc, view=vw, scan=name, corners=P["corners"], reproj_px=P["reproj_px"], ratio=P["ratio"], **device_stats(s, P, scale)))
    out.mkdir(parents=True, exist_ok=True)
    for sc in sorted({k[0] for k in scans}):
        sa, Pa, _ = scans[(sc, "A")]
        if Pa is None:
            continue
        G = small_rgb(sa["frames"][Pa["frame"]])
        nominal = gl_pose(Pa["R"], Pa["t"])
        f = sa["K"][0, 0] * 256 / 1920.0
        cy = sa["K"][1, 2] * 192 / 1440.0
        for vw in "BCDE":
            s, P, name = scans.get((sc, vw), (None, None, None))
            if P is None:
                res.append(dict(scene=sc, view=vw, scan=name, error="board not detected"))
                continue
            shifted = gl_pose(P["R"], P["t"])
            Rrel = P["R"] @ Pa["R"].T
            ang = math.degrees(math.acos(max(-1, min(1, (np.trace(Rrel) - 1) / 2))))
            src = small_rgb(s["frames"][P["frame"]])
            mid = min(len(s["Z"]) - 1, int(round(P["frame"] * len(s["Z"]) / max(s["nf"], 1))))
            depths = {"single frame": (crop(s["Z"][mid]), None),
                      "temporal median": (crop(np.median(s["Z"], 0)), None),
                      "single frame, low-confidence pixels removed": (crop(s["Z"][mid]), crop(s["C"][mid]) < 2)}
            rec = dict(scene=sc, view=vw, scan=name, rot_deg=ang, moved_m=float(np.linalg.norm(shifted[0] - nominal[0])),
                       none_mae=mae(src, G), cells={})
            for dn, (z, holes) in depths.items():
                o = {}
                for wn, rob in (("forward", False), ("backward", "rwo")):
                    w = RealWarp(f, cy, nominal, shifted, rob)
                    img, got = w.run(src, z, holes)
                    o[wn] = (img, got, {k: float(np.mean(v)) for k, v in w.stats.items()})
                joint = o["forward"][1] & o["backward"][1]
                for wn, (img, got, st) in o.items():
                    ig = gain(img, G, joint)
                    rec["cells"][f"{dn}|{wn}"] = dict(untransferred=float((~got).mean()), hf=hf(img), hf_ratio=hf(img) / hf(G),
                                                      mae=mae(ig, G), mae_joint=mae(ig, G, joint), **st)
                    if dn == "single frame":
                        imgs[(sc, vw, wn)] = img
            imgs[(sc, vw, "src")], imgs[(sc, "A", "gt")] = src, G
            res.append(rec)
    # ---- check of the board scale that does not use the LiDAR's absolute scale at the board: colour error against scale ----
    scan_scale = {}
    for sc_ in (0.86, 0.89, 0.92, 0.95, 0.98, 1.00, 1.03):
        errs = []
        for sc in sorted({k[0] for k in scans}):
            sa, Pa, _ = scans[(sc, "A")]
            G = small_rgb(sa["frames"][Pa["frame"]])
            f, cy = sa["K"][0, 0] * 256 / 1920.0, sa["K"][1, 2] * 192 / 1440.0
            for vw in "BCD":
                s, P, _ = scans[(sc, vw)]
                k_ = sc_ / scale
                w = RealWarp(f, cy, gl_pose(Pa["R"], Pa["t"] * k_), gl_pose(P["R"], P["t"] * k_), "rwo")
                img, got = w.run(small_rgb(s["frames"][P["frame"]]), crop(np.median(s["Z"], 0)))
                errs.append(mae(gain(img, G, got), G, got))
        scan_scale[f"{sc_:.2f}"] = float(np.mean(errs))
    print("colour error of the backward warp against the assumed board scale:", scan_scale)
    json.dump(dict(pairs=res, device=dev, board_scale=scale, lidar_ratio_median=auto, lidar_ratio_range=[min(ratios), max(ratios)],
                   colour_error_vs_scale=scan_scale), (out / "p4_results.json").open("w", encoding="utf-8"), indent=1)

    # ---- report ----
    ok = [r for r in res if "cells" in r]
    md = ["# P4: the two warps on real LiDAR depth (iPhone 16 Pro Max, Stray Scanner), image level", "",
          f"{len(dev)} of {len(rows)} clips with a board pose; {len(ok)} displaced views warped into view A of their scene "
          f"(5 scenes, static arm, no policy). Images: central 192x192 crop of the 256x192 depth grid.", "",
          "## Camera displacement measured from the board", "", "| scene | view | rotation (deg) | moved (cm) | board corners | reprojection (px) |", "|---|---|---|---|---|---|"]
    dv = {(d["scene"], d["view"]): d for d in dev}
    for r in ok:
        d = dv[(r["scene"], r["view"])]
        md.append(f"| {r['scene']} | {r['view']} | {r['rot_deg']:.1f} | {100 * r['moved_m']:.0f} | {d['corners']} | {d['reproj_px']:.2f} |")
    md += ["", "## Warp comparison (mean over the displaced views; paired difference backward - forward with a bootstrap over the pairs)", "",
           "| depth | metric | forward | backward | backward - forward (95%) |", "|---|---|---|---|---|"]
    summ = {}
    rng = np.random.default_rng(0)
    for dn in ("single frame", "temporal median", "single frame, low-confidence pixels removed"):
        for key, lab, sc_ in (("untransferred", "untransferred share (%)", 100), ("hf_ratio", "fragmentation (speckle relative to the real view)", 1),
                              ("mae", "colour error, whole image (0-255)", 1), ("mae_joint", "colour error, pixels both warps transferred", 1)):
            a = np.array([r["cells"][f"{dn}|forward"][key] for r in ok]) * sc_
            b = np.array([r["cells"][f"{dn}|backward"][key] for r in ok]) * sc_
            dd = b - a
            bs = [dd[rng.integers(0, len(dd), len(dd))].mean() for _ in range(5000)]
            lo, hi = np.quantile(bs, [.025, .975])
            summ[f"{dn}|{key}"] = dict(forward=float(a.mean()), backward=float(b.mean()), diff=float(dd.mean()), lo=float(lo), hi=float(hi), n=len(dd),
                                       backward_better=int((dd < 0).sum()))
            md.append(f"| {dn} | {lab} | {a.mean():.2f} | {b.mean():.2f} | {dd.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")
    md += ["", f"Uncorrected displaced image against the real view A: colour error {np.mean([r['none_mae'] for r in ok]):.1f}.", "",
           "## By view (single frame)", "", "| view | n | rotation (deg) | untransferred fwd / bwd (%) | fragmentation fwd / bwd | colour error fwd / bwd |", "|---|---|---|---|---|---|"]
    byview = {}
    for vw in "BCDE":
        rr = [r for r in ok if r["view"] == vw]
        if not rr:
            continue
        g = lambda w, k: float(np.mean([r["cells"][f"single frame|{w}"][k] for r in rr]))
        byview[vw] = dict(n=len(rr), rot=float(np.mean([r["rot_deg"] for r in rr])), unt=[100 * g("forward", "untransferred"), 100 * g("backward", "untransferred")],
                          hf=[g("forward", "hf_ratio"), g("backward", "hf_ratio")], mae=[g("forward", "mae"), g("backward", "mae")])
        b = byview[vw]
        md.append(f"| {vw} | {b['n']} | {b['rot']:.1f} | {b['unt'][0]:.1f} / {b['unt'][1]:.1f} | {b['hf'][0]:.2f} / {b['hf'][1]:.2f} | {b['mae'][0]:.1f} / {b['mae'][1]:.1f} |")
    med = lambda k: float(np.median([d[k] for d in dev if d.get(k) is not None]))
    devs = dict(k_temporal=med("k_temporal"), temporal_sd_mm=med("temporal_sd_mm_median"), board_bias_mm=med("board_bias_mm"), board_rms_mm=med("board_rms_mm"),
                board_depth_m=med("board_depth_m"), board_model_sigma_mm=med("board_model_sigma_mm"), print_ratio=med("print_ratio"),
                missing_frac=med("missing_frac"), edge_frac=med("edge_frac"), conf_frac=[float(np.median([d["conf_frac"][i] for d in dev])) for i in range(3)],
                conf0_on_edges=med("conf0_on_edges"))
    devs["k_board_rms"] = devs["board_rms_mm"] / devs["board_model_sigma_mm"]
    md += ["", "## The device's depth error (medians over the clips)", "",
           f"- Temporal noise of a static scene: {devs['temporal_sd_mm']:.2f} mm (high-confidence pixels); the error model's noise term matches it at k = {devs['k_temporal']:.2f}.",
           f"- Board plane (known geometry) at {devs['board_depth_m']:.2f} m: bias {devs['board_bias_mm']:+.1f} mm, RMS {devs['board_rms_mm']:.1f} mm "
           f"(the model's sigma at that distance for k = 1 is {devs['board_model_sigma_mm']:.1f} mm, so k = {devs['k_board_rms']:.1f} by this measure).",
           f"- Missing depth: {100 * devs['missing_frac']:.2f}% of pixels. Depth-edge band (model's definition): {100 * devs['edge_frac']:.1f}% of pixels; "
           f"{100 * devs['conf0_on_edges']:.0f}% of them have the lowest confidence.",
           f"- Confidence 0 / 1 / 2: {100 * devs['conf_frac'][0]:.0f}% / {100 * devs['conf_frac'][1]:.0f}% / {100 * devs['conf_frac'][2]:.0f}% of pixels.",
           f"- Board scale: LiDAR depth at the board corners / depth from the board pose with 55 mm squares = {auto:.3f} (range {min(ratios):.3f}-{max(ratios):.3f} over the clips). "
           f"The analysis uses squares of {55 * scale:.1f} mm (scale {scale:.3f}); with that scale the residual ratio at the board centre is {devs['print_ratio']:.3f}.",
           "- Colour error of the backward warp (views B-D, temporal-median depth) against the assumed board scale: " + ", ".join(f"{k}: {v:.1f}" for k, v in scan_scale.items()) + "."]
    (out / "p4_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    json.dump(dict(summary=summ, by_view=byview, device=devs, n_pairs=len(ok), board_scale=scale, lidar_ratio_median=auto,
                   lidar_ratio_range=[min(ratios), max(ratios)], colour_error_vs_scale=scan_scale), (out / "p4_summary.json").open("w", encoding="utf-8"), indent=1)
    for (sc, vw, kind), im in imgs.items():
        cv2.imwrite(str(out / f"s{sc}_{vw}_{kind}.png"), cv2.cvtColor(im, cv2.COLOR_RGB2BGR))
    print("\n".join(md))


if __name__ == "__main__":
    a = sys.argv[1:]
    o = None
    if "--out" in a:
        i = a.index("--out")
        o = Path(a[i + 1])
        del a[i:i + 2]
    if "--scale" in a:
        i = a.index("--scale")
        SC = float(a[i + 1])
        del a[i:i + 2]
    else:
        SC = None
    root = Path(a[0])
    sys.stdout.reconfigure(encoding="utf-8")
    main(root, o or root / "out", SC)
