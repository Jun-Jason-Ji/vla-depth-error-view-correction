"""在 LIBERO 仿真里评测一个策略，可以把第三人称相机（agentview）挪到别的位置。

    python libero_eval.py --suite libero_spatial --camera yaw+10 --trials 5 --out results/eval

策略通过 openpi 的 websocket 服务取得（--port），或者用 --policy dummy 不连服务、
只发零动作（用来检查仿真、相机和记录是否正常）。

相机写法（可用逗号组合，例如 yaw+10,pitch-5）：
    nominal      训练时的位置
    yaw+10       绕场景中心的竖直轴转 10 度（从上往下看逆时针为正）
    pitch+10     绕场景中心抬高 10 度
    dolly+10     离场景中心远 10%
    right+5      沿相机自身的右方向平移 5 厘米（不转向）
    up+5         沿相机自身的上方向平移 5 厘米（不转向）
“场景中心”是相机光轴上离各物体平均位置最近的点。腕部相机不动。

每一回合写一行 JSON，已有的回合再次运行时跳过。
"""
import argparse
import collections
import json
import math
import os
import pathlib
import re
import time

import numpy as np

MAX_STEPS = {"libero_spatial": 220, "libero_object": 280, "libero_goal": 300, "libero_10": 520, "libero_90": 400}
DUMMY_ACTION = [0.0] * 6 + [-1.0]
RENDER = 256      # 训练数据的渲染分辨率
RESIZE = 224


def parse_camera(spec):
    if spec == "nominal":
        return {}
    out = {}
    for part in spec.split(","):
        m = re.fullmatch(r"(yaw|pitch|dolly|right|up)([+-]\d+(?:\.\d+)?)", part)
        if not m:
            raise SystemExit(f"看不懂的相机写法：{part}")
        out[m.group(1)] = float(m.group(2))
    return out


def _axis_rot(axis, deg):
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    a = math.radians(deg)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * (k @ k)


class Camera:
    """记住 agentview 的原始位姿，每个回合重置后按同一个偏移重新摆放。"""

    def __init__(self, params):
        self.params = params

    def apply(self, env):
        import mujoco
        m = env.sim.model._model
        d = env.sim.data._data
        cid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_CAMERA, "agentview")
        assert cid >= 0 and m.cam_bodyid[cid] == 0, "agentview 应当固定在世界坐标系里"
        # 环境重置会重建模型，所以这里读到的总是原始位姿
        pos = m.cam_pos[cid].copy()
        rot = np.zeros(9)
        mujoco.mju_quat2Mat(rot, m.cam_quat[cid])
        rot = rot.reshape(3, 3)            # 列向量：相机的右、上、后
        info = {"nominal_pos": pos.tolist()}
        self.fovy = float(m.cam_fovy[cid])
        self.nominal = self.current = (pos, rot)
        if not self.params:
            return info
        forward = -rot[:, 2]
        free = [j for j in range(m.njnt) if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE]
        centroid = np.mean([d.xpos[m.jnt_bodyid[j]] for j in free], axis=0)
        pivot = pos + forward * float(np.dot(centroid - pos, forward))
        p = self.params
        turn = np.eye(3)
        if "yaw" in p:
            turn = _axis_rot([0, 0, 1], p["yaw"]) @ turn
        if "pitch" in p:
            # 绕相机的右方向转；正值让相机升高
            turn = _axis_rot(turn @ rot[:, 0], -p["pitch"]) @ turn
        new_pos = pivot + turn @ (pos - pivot)
        new_rot = turn @ rot
        if "dolly" in p:
            new_pos = pivot + (1 + p["dolly"] / 100.0) * (new_pos - pivot)
        new_pos = new_pos + new_rot[:, 0] * p.get("right", 0.0) / 100.0 + new_rot[:, 1] * p.get("up", 0.0) / 100.0
        quat = np.zeros(4)
        mujoco.mju_mat2Quat(quat, new_rot.reshape(-1))
        self.current = (new_pos, new_rot)
        m.cam_pos[cid] = new_pos
        m.cam_quat[cid] = quat
        env.sim.forward()
        info.update(pivot=pivot.tolist(), pos=new_pos.tolist(),
                    moved_m=float(np.linalg.norm(new_pos - pos)))
        return info


class Remote:
    """openpi 策略服务的客户端。不发心跳：服务端第一次推理要编译，期间答不了心跳。"""

    def __init__(self, host, port):
        import websockets.sync.client
        from openpi_client import msgpack_numpy
        self.np_pack = msgpack_numpy
        self.packer = msgpack_numpy.Packer()
        deadline = time.time() + 1800
        while True:
            try:
                self.ws = websockets.sync.client.connect(
                    f"ws://{host}:{port}", compression=None, max_size=None, ping_interval=None)
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(5)
        self.metadata = msgpack_numpy.unpackb(self.ws.recv())

    def infer(self, obs):
        self.ws.send(self.packer.pack(obs))
        reply = self.ws.recv()
        if isinstance(reply, str):
            raise RuntimeError("策略服务出错：\n" + reply)
        return self.np_pack.unpackb(reply)["actions"]


class Dummy:
    def infer(self, obs):
        return np.tile(np.array(DUMMY_ACTION), (10, 1))


class Warp:
    """视角校正：把偏移后的相机拍到的画面变回训练视角。不用学习，只用两个相机位姿
    （真机上由固定参照物标定得到；仿真里直接读）。画面都按“第 0 行在上”的朝向处理。

    plane  只用彩色图：假设画面里的东西都在桌面这个平面上，逐像素换算。桌面上的点是准的，
           有高度的物体会有视差误差。
    depth  用彩色图加深度图：每个像素按自己的深度搬到训练视角；搬不到的空洞用 plane 的结果补。
    """

    RW_FILL = 12      # rw：训练视角里补空隙最多向里长几圈（像素）
    RW_OCC = 0.03     # rwo：比偏移相机看到的深度远 3%（再加 1 cm）以上，算被挡住

    def __init__(self, env, camera, kind, size, belief=None, depth_noise=0.0, holes=0.0, rng=None,
                 smooth=0.0, scale=1.0, median=False, fill=False, mono=None, align=False, robust=False,
                 sensor=0.0, ref=None):
        """belief：以为的偏移相机位姿 (pos, rot)；默认就是真实位姿。标定误差实验里传入带误差的位姿。
        depth_noise：深度图逐像素的相对噪声（标准差，0.02 = 2%），每一帧重新抽。holes：深度图里缺失像素的比例（成片缺失）。
        第五轮加的（都只对 depth 起作用）：
          smooth  成片的低频相对误差（标准差，0.02 = 2%），每个回合抽一次，整个回合不变
          scale   整体比例误差（1.05 = 深度都偏大 5%）
          median  先对深度图做 5×5 中值滤波再校正（对付逐像素噪声）
          fill    缺失的深度用周围的值补上再校正（默认是缺失的像素不搬、用 plane 的结果补）
          mono    单目深度客户端：不用渲染出来的深度，改用模型从彩色图估计的深度
          align   单目深度按桌面平面做一次比例和偏移的对齐（真机上桌面平面由固定参照物标定得到）
        第六轮加的：
          robust  抗噪声的搬法（见 _robust）："rw"，或 "rwo"（再加遮挡检查）；默认 False 是逐像素直接搬颜色
        第九轮加的：
          sensor  像深度相机的误差的强度倍数（见 _sensor），0 = 不加
          ref     robust="fzr" 用的参考图：训练视角下拍的一张同任务的画面（别的初始状态），用来补空洞
        每一帧都另外用真实深度、真实位姿算一遍应当搬到的位置，和实际搬到的位置比，记下像素误差（stats）。"""
        import mujoco
        self.kind, self.n = kind, size
        self.sim = env.sim
        m, d = env.sim.model._model, env.sim.data._data
        (self.pn, self.rn), (self.ps, self.rs) = camera.nominal, belief or camera.current
        self.pt, self.rt = camera.current                    # 真实位姿，只用来算像素误差
        self.depth_noise, self.rng = depth_noise, rng or np.random.default_rng(0)
        self.scale, self.median, self.fill, self.mono, self.align = scale, median, fill, mono, align
        self.robust = robust
        self.sensor, self.ref, self._sn_prev = sensor, ref, None
        assert robust != "fzr" or ref is not None, "fzr 需要参考图"
        self.sn_holes = None
        if sensor > 0:                                       # 反光、透明表面上成片测不到：每个回合固定的位置（单独的随机数流）
            import cv2
            r3 = np.random.default_rng([int(self.rng.integers(1 << 62)), 9])
            field = cv2.GaussianBlur(r3.normal(size=(size, size)).astype(np.float32), (0, 0), 5)
            self.sn_holes = field < np.quantile(field, min(0.02 * sensor, 0.5))
        self.holes = None
        if holes > 0:                                        # 成片的缺失：平滑后的随机场取最低的那一部分
            import cv2
            field = cv2.GaussianBlur(self.rng.normal(size=(size, size)).astype(np.float32), (0, 0), 6)
            self.holes = field < np.quantile(field, holes)
        self.smooth = None
        if smooth > 0:                                       # 低频误差场：单独的随机数流，不影响上面的缺失位置
            import cv2
            r2 = np.random.default_rng(self.rng.integers(1 << 62))
            field = cv2.GaussianBlur(r2.normal(size=(size, size)).astype(np.float32), (0, 0), 24)
            self.smooth = 1 + smooth * (field - field.mean()) / max(field.std(), 1e-9)
        self.stats = collections.defaultdict(list)
        self.table_z = None
        self.f = 0.5 * size / math.tan(math.radians(camera.fovy) / 2)
        self.c = size / 2 - 0.5
        free = [m.jnt_bodyid[j] for j in range(m.njnt) if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE]
        self.plane_z = float(np.median([d.xpos[b][2] for b in free]))    # 物体所在的台面高度
        v, u = np.mgrid[0:size, 0:size].astype(float)
        self.ray = np.stack([(u - self.c) / self.f, -(v - self.c) / self.f, -np.ones_like(u)], -1)   # 相机坐标系里的视线
        # plane：训练视角的每个像素 -> 台面上的点 -> 偏移相机里的像素
        dirs = self.ray @ self.rn.T
        dz = np.where(np.abs(dirs[..., 2]) < 1e-9, 1e-9, dirs[..., 2])
        dist = (self.plane_z - self.pn[2]) / dz
        dist = np.where(dist > 0, dist, 1e3)                 # 看不到台面的视线：当作很远
        pts = self.pn + dirs * dist[..., None]
        self.map_x, self.map_y, ok = self._project(pts, self.ps, self.rs)
        self.map_x = np.where(ok, self.map_x, -10).astype(np.float32)
        self.map_y = np.where(ok, self.map_y, -10).astype(np.float32)

    def _project(self, pts, pos, rot):
        pc = (pts - pos) @ rot
        depth = -pc[..., 2]
        safe = np.where(depth > 1e-6, depth, 1.0)
        return self.c + self.f * pc[..., 0] / safe, self.c - self.f * pc[..., 1] / safe, depth > 1e-6

    def __call__(self, rgb, depth=None):
        import cv2
        out = cv2.remap(rgb, self.map_x, self.map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        if self.kind != "depth":
            return out
        from robosuite.utils.camera_utils import get_real_depth_map
        z_true = np.asarray(get_real_depth_map(self.sim, depth.reshape(self.n, self.n)), np.float64)
        if self.table_z is None:
            self.table_z = self._table_height(z_true)
        if self.mono is not None:
            z = self.mono.depth(rgb).astype(np.float64)
            self.stats["mono_ms"].append(self.mono.last_ms)
            if self.align:
                z = self._align(z)
        else:
            z = z_true.copy()
        if self.smooth is not None:
            z = z * self.smooth
        if self.scale != 1.0:
            z = z * self.scale
        if self.depth_noise > 0:
            z = z * (1 + self.depth_noise * self.rng.standard_normal(z.shape))
        holes = self.holes
        if self.sensor > 0:
            z, miss = self._sensor(z)
            holes = miss if holes is None else (holes | miss)
        if self.median:
            z = cv2.medianBlur(z.astype(np.float32), 5).astype(np.float64)
        if holes is not None and self.fill:
            z = fill_holes(z, holes)
            holes = None
        z = np.maximum(z, 1e-3)
        pts = self.ps + (self.ray * z[..., None]) @ self.rs.T
        x, y, ok = self._project(pts, self.pn, self.rn)
        zn = -((pts - self.pn) @ self.rn)[..., 2]
        xi, yi = np.rint(x).astype(int), np.rint(y).astype(int)
        ok &= (xi >= 0) & (xi < self.n) & (yi >= 0) & (yi < self.n)
        if holes is not None:
            ok &= ~holes                                     # 没有深度的像素不搬，留给 plane 的结果补
        # 像素误差：同一个像素，用真实深度和真实位姿应当搬到哪里，和实际搬到的位置差多少
        pt = self.pt + (self.ray * z_true[..., None]) @ self.rt.T
        xt, yt, okt = self._project(pt, self.pn, self.rn)
        both = ok & okt & (xt >= 0) & (xt < self.n) & (yt >= 0) & (yt < self.n)
        if both.any():
            e = np.hypot(x[both] - xt[both], y[both] - yt[both])
            self.stats["px_med"].append(float(np.median(e)))
            self.stats["px_p90"].append(float(np.quantile(e, 0.9)))
            self.stats["zrel_med"].append(float(np.median(np.abs(z[both] / z_true[both] - 1))))
        if self.robust == "fzr":
            return self._fzr(rgb, z, xi, yi, zn, ok)
        if self.robust:
            return self._robust(rgb, z, out, xi, yi, zn, ok)
        order = np.argsort(-zn[ok])                          # 先画远的，近的盖在上面
        img = np.zeros_like(rgb)
        hit = np.zeros((self.n, self.n), np.uint8)
        img[yi[ok][order], xi[ok][order]] = rgb[ok][order]
        hit[yi[ok], xi[ok]] = 1
        # 放大造成的细缝：周围大多有值的空洞用邻居的平均补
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
        return img

    def _robust(self, rgb, z, out, xi, yi, zn, ok):
        """抗噪声的搬法（rw）：不直接搬颜色，先只把深度搬到训练视角（同一格取最近的），
        在训练视角里补空隙（取周围较远的值，空隙多是被挡住的背景）、做 5×5 中值滤波，
        再从训练视角的每个像素反算回偏移相机里去取颜色（双线性插值）。
        深度的零散噪声只让取色位置轻微抖动，不会把画面打散成空洞和杂点。"""
        import cv2
        n = self.n
        zt = np.full(n * n, np.inf, np.float32)
        np.minimum.at(zt, yi[ok] * n + xi[ok], zn[ok].astype(np.float32))
        zt = zt.reshape(n, n)
        have = np.isfinite(zt)
        self.stats["hit_frac"].append(float(have.mean()))
        zt = np.where(have, zt, 0).astype(np.float32)
        filled = have.copy()
        kernel = np.ones((3, 3), np.uint8)
        for _ in range(self.RW_FILL):
            if filled.all():
                break
            grow = cv2.dilate(zt, kernel)                    # 3×3 里最大（最远）的已有深度
            new = ~filled & (grow > 0)
            zt[new] = grow[new]
            filled |= new
        zt = cv2.medianBlur(zt, 5)
        zt = np.where(filled, zt, 0)
        self.stats["crack_frac"].append(float((filled & ~have).mean()))
        # 训练视角的像素 -> 三维点 -> 以为的偏移相机里的像素
        pts = self.pn + (self.ray * zt[..., None].astype(np.float64)) @ self.rn.T
        mx, my, vis = self._project(pts, self.ps, self.rs)
        inside = filled & (zt > 0) & vis & (mx > -0.5) & (mx < n - 0.5) & (my > -0.5) & (my < n - 0.5)
        fx, fy = np.where(inside, mx, -10).astype(np.float32), np.where(inside, my, -10).astype(np.float32)
        img = cv2.remap(rgb, fx, fy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        img[~inside] = (out if self.ref is None else self.ref)[~inside]     # ref：搬不到的地方用参考图补
        self.stats["plane_frac"].append(float((~inside).mean()))
        if self.robust == "rwo":
            # 遮挡检查：这个点在偏移相机里被更近的东西挡住了（补出来的背景常见），取到的是前面物体的颜色，
            # 改用周围没被挡的像素补（深度先做中值滤波，免得噪声把可见的点误判成被挡）
            zs = cv2.remap(cv2.medianBlur(z.astype(np.float32), 5), fx, fy, cv2.INTER_NEAREST,
                           borderMode=cv2.BORDER_CONSTANT, borderValue=1e3)
            ds = -((pts - self.ps) @ self.rs)[..., 2]
            occ = inside & (zs < ds * (1 - self.RW_OCC) - 0.01)
            self.stats["occ_frac"].append(float(occ.mean()))
            if occ.any():
                img = cv2.inpaint(img, occ.astype(np.uint8), 3, cv2.INPAINT_TELEA)
        return img

    SN_A, SN_B, SN_Z0 = 0.0012, 0.0019, 0.4     # 轴向噪声 σ(z) = A + B·(z − Z0)²，单位米（Nguyen 等 2012 对 Kinect 的拟合）
    SN_RHO = 0.5                                # 前后两次取图之间噪声的相关系数
    SN_EDGE = 0.03                              # 3×3 邻域里深度相差超过 3 cm + 3% 算深度边缘

    def _sensor(self, z):
        """像深度相机的误差（强度倍数 k = self.sensor）。和 dn（每帧每像素独立的相对噪声）不同：
          1. 轴向噪声随距离的平方增长：σ(z) = k·(A + B·(z − Z0)²)；相邻像素相关（高斯平滑，σ = 1 像素），
             前后帧相关（一阶自回归，相关系数 SN_RHO）
          2. 深度边缘：边缘带（k < 2 时 1 个像素宽，否则 2 个）里一半的像素测不到，另一半是“飞点”
             （取前景和背景之间的随机值）
          3. 成片测不到：每个回合固定 2%·k 的像素（见 __init__ 的 sn_holes）
        参数是按公开的噪声模型取的量级，没有对着某一台相机标定。返回（带误差的深度，测不到的像素）。"""
        import cv2
        n = self.n
        e = cv2.GaussianBlur(self.rng.standard_normal((n, n)).astype(np.float32), (0, 0), 1.0)
        e = (e / max(float(e.std()), 1e-9)).astype(np.float64)
        if self._sn_prev is not None:
            e = self.SN_RHO * self._sn_prev + math.sqrt(1 - self.SN_RHO ** 2) * e
        self._sn_prev = e
        sigma = self.sensor * (self.SN_A + self.SN_B * (z - self.SN_Z0) ** 2)
        zf = z.astype(np.float32)
        k3 = np.ones((3, 3), np.uint8)
        lo, hi = cv2.erode(zf, k3).astype(np.float64), cv2.dilate(zf, k3).astype(np.float64)
        edge = (hi - lo) > (self.SN_EDGE + 0.03 * z)
        if self.sensor >= 2:
            edge = cv2.dilate(edge.astype(np.uint8), k3) > 0
        u = self.rng.random((n, n))
        fly = edge & (u >= 0.5)
        out = z + sigma * e
        out[fly] = lo[fly] + (hi[fly] - lo[fly]) * self.rng.random(int(fly.sum()))
        miss = (edge & (u < 0.5)) | self.sn_holes
        self.stats["sn_miss"].append(float(miss.mean()))
        self.stats["sn_edge"].append(float(edge.mean()))
        self.stats["sn_sigma_mm"].append(float(1000 * np.median(sigma)))
        return np.maximum(out, 1e-3), miss

    FZ_REJECT = 0.03                            # fzr：和上下左右任一邻居的深度相差超过 3% 的像素不搬（飞点）

    def _fzr(self, rgb, z, xi, yi, zn, ok):
        """对照用的前向搬法（fzr）：近期同类工作里常见的做法。
        先剔除深度边缘上的像素（和任一相邻像素的深度相差超过 3%），其余像素按远近前向搬到训练视角
        （近的盖住远的），单个像素宽的细缝用邻居的平均补，剩下的空洞用训练视角的参考图补。
        和旧搬法的区别：多了飞点剔除，空洞不用平面换算的结果补，改用参考图。不单独渲染机械臂。"""
        import cv2
        zf = z.astype(np.float64)
        bad = np.zeros(zf.shape, bool)
        d = np.abs(zf[1:, :] - zf[:-1, :]) > self.FZ_REJECT * np.minimum(zf[1:, :], zf[:-1, :])
        bad[1:, :] |= d
        bad[:-1, :] |= d
        d = np.abs(zf[:, 1:] - zf[:, :-1]) > self.FZ_REJECT * np.minimum(zf[:, 1:], zf[:, :-1])
        bad[:, 1:] |= d
        bad[:, :-1] |= d
        ok = ok & ~bad
        order = np.argsort(-zn[ok])                          # 先画远的，近的盖在上面
        img = np.zeros_like(rgb)
        hit = np.zeros((self.n, self.n), np.uint8)
        img[yi[ok][order], xi[ok][order]] = rgb[ok][order]
        hit[yi[ok], xi[ok]] = 1
        cnt = cv2.blur(hit.astype(np.float32), (3, 3))
        avg = cv2.blur(img.astype(np.float32), (3, 3)) / np.maximum(cnt, 1e-6)[..., None]
        crack = (hit == 0) & (cnt > 5.5 / 9)
        img[crack] = np.clip(avg[crack], 0, 255).astype(np.uint8)
        hole = (hit == 0) & ~crack
        img[hole] = self.ref[hole]
        self.stats["hit_frac"].append(float(hit.mean()))
        self.stats["crack_frac"].append(float(crack.mean()))
        self.stats["ref_frac"].append(float(hole.mean()))
        self.stats["reject_frac"].append(float(bad.mean()))
        return img

    def _table_height(self, z_true):
        """桌面高度：第一帧用真实深度反投影，取物体中心高度以下最多的那一档高度（1 cm 一档）。
        相当于真机上用平放在桌面的固定参照物标定一次桌面；只给单目深度的对齐用。"""
        pts = self.pt + (self.ray * z_true[..., None]) @ self.rt.T
        h = pts[..., 2].ravel()
        h = h[(h > self.plane_z - 0.3) & (h < self.plane_z + 0.005)]
        if h.size < 100:
            return self.plane_z
        hist, edges = np.histogram(h, bins=np.arange(self.plane_z - 0.3, self.plane_z + 0.015, 0.01))
        i = int(np.argmax(hist))
        sel = h[(h >= edges[i]) & (h < edges[i + 1])]
        return float(np.median(sel))

    def _align(self, zm):
        """单目深度 zm -> a·zm + b：在“以为的”相机位姿下，视线落在桌面平面上的像素给出参照深度，
        用截尾最小二乘拟合（每轮只保留残差最小的一半，物体和墙面自然被去掉）。"""
        dirs = self.ray @ self.rs.T
        dz = np.where(np.abs(dirs[..., 2]) < 1e-9, -1e-9, dirs[..., 2])
        zp = (self.table_z - self.ps[2]) / dz               # 视线方向的 z 分量是 -1，所以 t 就是沿光轴的深度
        sel = (zp > 0.05) & (zp < 3.0) & np.isfinite(zm) & (zm > 0)
        if sel.sum() < 200:
            self.stats["align_fail"].append(1)
            return zm
        u, v = zm[sel], zp[sel]
        a, b = 1.0, 0.0
        for _ in range(4):
            A = np.stack([u, np.ones_like(u)], 1)
            a, b = np.linalg.lstsq(A, v, rcond=None)[0]
            r = np.abs(a * u + b - v)
            keep = r <= np.quantile(r, 0.5)
            u, v = u[keep], v[keep]
        self.stats["align_a"].append(float(a))
        self.stats["align_b"].append(float(b))
        return a * zm + b

    def summary(self):
        out = {k: round(float(np.mean(v)), 4) for k, v in self.stats.items() if v}
        out["frames"] = len(self.stats.get("px_med", []))
        if self.table_z is not None:
            out.update(table_z=round(self.table_z, 4), plane_z=round(self.plane_z, 4))
        return out


def fill_holes(z, holes, max_iter=200):
    """缺失的深度用周围已有值的平均一圈一圈往里补。"""
    import cv2
    z = z.astype(np.float32).copy()
    have = (~holes).astype(np.float32)
    z[holes] = 0
    for _ in range(max_iter):
        if have.min() > 0:
            break
        s = cv2.blur(z * have, (5, 5))
        c = cv2.blur(have, (5, 5))
        new = (have == 0) & (c > 0)
        z[new] = s[new] / c[new]
        have[new] = 1
    return z.astype(np.float64)


class MonoDepth:
    """单目深度服务（depth_server.py）的客户端：发 uint8 彩色图，收 float32 深度（米）。只用标准库。"""

    def __init__(self, url):
        import http.client
        self.host, port = url.rsplit(":", 1)
        self.port = int(port)
        self.http = http.client
        self.conn = None
        self.last_ms = 0.0

    def depth(self, rgb):
        rgb = np.ascontiguousarray(rgb, np.uint8)
        h, w = rgb.shape[:2]
        for attempt in range(3):
            try:
                if self.conn is None:
                    self.conn = self.http.HTTPConnection(self.host, self.port, timeout=120)
                tic = time.time()
                self.conn.request("POST", "/depth", body=rgb.tobytes(), headers={"X-H": str(h), "X-W": str(w)})
                resp = self.conn.getresponse()
                data = resp.read()
                self.last_ms = 1000 * (time.time() - tic)
                if resp.status != 200:
                    raise RuntimeError(data[:300].decode("utf-8", "replace"))
                return np.frombuffer(data, np.float32).reshape(h, w)
            except Exception as exc:
                self.conn = None
                if attempt == 2:
                    raise RuntimeError(f"深度服务出错：{exc!r}")
                time.sleep(2)


class Gate:
    """接触门控：策略合上夹爪后，用两个手指的受力（相当于真机上的两片压力传感器）判断是不是真的夹住了。

    check  合爪后等夹爪到位，两指都有力才算夹住；没夹住就张开、抬高一点，让策略重新来。
           夹住之后如果夹爪还合着、力却没了（滑脱或掉落），同样张开重来。
    lift   在 check 之上加“试抬”：夹住后先小幅抬起，抬完两指仍有力才放行。
    每回合最多重来 MAX_RETRY 次，之后门控不再干预，保证不会无限循环。
    """

    SETTLE, LOST, MAX_RETRY, FORCE = 10, 3, 3, 0.5
    LIFT = [[0, 0, 0.3, 0, 0, 0, 1.0]] * 6
    RECOVER = [[0, 0, 0, 0, 0, 0, -1.0]] * 3 + [[0, 0, 0.5, 0, 0, 0, -1.0]] * 8

    def __init__(self, env, kind):
        import mujoco
        self.mj, self.kind = mujoco, kind
        self.m, self.d = env.sim.model._model, env.sim.data._data
        geoms = env.env.robots[0].gripper.important_geoms
        self.finger = {}
        for side in ("left_finger", "right_finger"):
            for n in geoms[side]:
                g = mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_GEOM, n)
                assert g >= 0, n
                self.finger[g] = side
        self.robot_root = self.m.body_rootid[self.m.geom_bodyid[next(iter(self.finger))]]
        self.pending = collections.deque()
        self.state, self.nc, self.lost, self.checked, self.confirmed = "policy", 0, 0, False, False
        self.stats = dict(checks=0, empty=0, lift_fail=0, drops=0, recoveries=0, injected=0, events=[])
        self.grip_q = env.env.robots[0]._ref_gripper_joint_pos_indexes
        if kind == "observe":               # 只看不动：记下每一步的指令、两指受力、指间开度，用来离线定判据
            self.stats["trace"] = []

    def forces(self):
        """两个手指各自受到的、来自机器人以外物体的法向力（牛）。"""
        m, d, out = self.m, self.d, {"left_finger": 0.0, "right_finger": 0.0}
        buf = np.zeros(6)
        for i in range(d.ncon):
            c = d.contact[i]
            for g, o in ((c.geom1, c.geom2), (c.geom2, c.geom1)):
                if g in self.finger and m.body_rootid[m.geom_bodyid[o]] != self.robot_root:
                    self.mj.mj_contactForce(m, d, i, buf)
                    out[self.finger[g]] += abs(buf[0])
        return out

    def both(self):
        return min(self.forces().values()) > self.FORCE

    def _recover(self, t, why):
        if self.kind == "observe":
            self.stats["events"].append([t, why])
            self.confirmed, self.checked = False, True
            return False
        if self.stats["recoveries"] >= self.MAX_RETRY:
            self.confirmed, self.checked = False, True       # 用完次数：这次合爪不再管
            return False
        self.stats["recoveries"] += 1
        self.stats["events"].append([t, why])
        self.pending.extend(self.RECOVER)
        self.state = "recover"
        return True

    def update(self, t, action, injected):
        """每步之后调用。返回 True 表示策略手里剩下的动作要作废、重新推理。"""
        if self.kind == "observe":
            f, q = self.forces(), self.d.qpos[self.grip_q]
            self.stats["trace"].append([t, round(float(action[-1]), 2), round(f["left_finger"], 1),
                                        round(f["right_finger"], 1), round(float(abs(q[0] - q[1])), 4)])
        if injected:
            self.stats["injected"] += 1
            if self.pending:
                return False
            if self.state == "lift":
                self.state = "policy"
                if self.both():
                    self.confirmed, self.lost = True, 0
                    return True
                self.stats["lift_fail"] += 1
                self._recover(t, "lift_fail")
                return True
            self.state, self.nc, self.checked, self.confirmed = "policy", 0, False, False
            return True
        if float(action[-1]) <= 0:
            self.nc, self.checked, self.confirmed = 0, False, False
            return False
        self.nc += 1
        if not self.checked and self.nc >= self.SETTLE:
            self.checked = True
            self.stats["checks"] += 1
            if not self.both():
                self.stats["empty"] += 1
                return self._recover(t, "empty")
            if self.kind == "lift":
                self.pending.extend(self.LIFT)
                self.state = "lift"
                return True
            self.confirmed, self.lost = True, 0
        elif self.confirmed:
            self.lost = 0 if self.both() else self.lost + 1
            if self.lost >= self.LOST:
                self.confirmed = False
                self.stats["drops"] += 1
                return self._recover(t, "drop")
        return False


class Diag:
    """每一步看夹爪和物体的接触，回合结束后给出：碰到过谁、两指夹住过谁、抬起过谁、谁在夹着时掉了。
    只读仿真状态，不影响策略。用来把失败分成：没碰到 / 抓空 / 中途掉落 / 抓起来了但没完成。"""

    LIFT = 0.02       # 物体比开始时高出这么多米并且被两指夹着，算抬起

    def __init__(self, env):
        import mujoco
        self.m, self.d = env.sim.model._model, env.sim.data._data
        m = self.m
        self.obj = {}                       # 自由物体的根 body 编号 -> 名字
        for j in range(m.njnt):
            if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE:
                b = m.jnt_bodyid[j]
                self.obj[b] = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_BODY, b)
        names = env.env.robots[0].gripper.contact_geoms
        self.grip = {}                      # 夹爪碰撞体编号 -> 所在 body
        for n in names:
            g = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, n)
            if g >= 0:
                self.grip[g] = m.geom_bodyid[g]
        self.z0 = {b: float(self.d.xpos[b][2]) for b in self.obj}
        self.touched, self.pinched, self.lifted, self.dropped = {}, {}, {}, {}
        self.held = set()
        self.closes, self.was_closed = 0, False
        try:
            self.interest = list(env.env.obj_of_interest)
        except Exception:
            self.interest = []

    def step(self, t, action):
        m, d = self.m, self.d
        closed = float(action[-1]) > 0
        if closed and not self.was_closed:
            self.closes += 1
        self.was_closed = closed
        fingers = {}                        # 物体 -> 碰到它的夹爪 body 集合
        for i in range(d.ncon):
            c = d.contact[i]
            for g, o in ((c.geom1, c.geom2), (c.geom2, c.geom1)):
                if g in self.grip:
                    root = m.body_rootid[m.geom_bodyid[o]]
                    if root in self.obj:
                        fingers.setdefault(root, set()).add(self.grip[g])
        for b, fs in fingers.items():
            self.touched.setdefault(b, t)
            if len(fs) >= 2:
                self.pinched.setdefault(b, t)
                if d.xpos[b][2] - self.z0[b] > self.LIFT:
                    self.lifted.setdefault(b, t)
                    self.held.add(b)
        for b in list(self.held):
            if len(fingers.get(b, ())) < 2:
                self.held.discard(b)
                if closed:                  # 夹爪还在合着，物体却离开了两指
                    self.dropped.setdefault(b, t)

    def result(self):
        name = lambda x: {self.obj[b]: t for b, t in x.items()}
        return dict(closes=self.closes, touched=name(self.touched), pinched=name(self.pinched),
                    lifted=name(self.lifted), dropped=name(self.dropped), interest=self.interest)


CALIB = re.compile(r"(erot|etr|dn|dh|dscm|dsc|ds|sn)(\d+(?:p\d+)?)")     # 小数点写成 p，例如 erot0p5 = 0.5 度
DEPTH_OPTS = {"med", "fill", "mono", "monoA", "rw", "rwo", "fzr", "ref"}


def parse_calib(tokens):
    """标定误差和深度图质量，只对 depth 校正起作用：
        erotN  以为的相机朝向差 N 度（绕随机轴）      etrN  以为的相机位置差 N 厘米（随机方向）
        dnN    深度图逐像素相对噪声 N%（每帧重抽）    dhN   深度图成片缺失 N% 的像素
        dsN    成片的低频相对误差 N%（每回合抽一次）   dscN / dscmN  深度整体偏大 / 偏小 N%
    另外几个不带数字的开关（DEPTH_OPTS）：med 中值滤波、fill 补缺失、mono 单目深度、monoA 单目深度并按桌面对齐、
    rw 抗噪声的搬法（先搬深度、在训练视角里滤波，再反向取颜色）、rwo 在 rw 上加遮挡检查。
    第九轮加的：snN 像深度相机的误差（见 Warp._sensor），N 是强度倍数；
    fzr 对照用的前向搬法：先剔除深度边缘上的飞点，再按远近前向搬，剩下的空洞用一张训练视角的参考图补。
    ref 和 rw / rwo 一起用：搬不到的地方不用平面换算的结果补，改用同一张参考图补（把“搬法”和“用什么补”分开比较）。
    误差的方向每个回合随机抽，但由 (种子, 任务, 回合) 决定，同一回合重跑时一样。"""
    out = {}
    for tok in tokens:
        m = CALIB.fullmatch(tok)
        out[m.group(1)] = float(m.group(2).replace("p", "."))
    return out


def unit(rng):
    v = rng.normal(size=3)
    return v / np.linalg.norm(v)


def calib_belief(camera, calib, key):
    """真实的偏移相机位姿加上标定误差，得到校正时以为的位姿；同时返回记录用的信息。
    key = (种子, 任务, 回合)。转轴和平移方向各用一个独立的随机数流：同一回合里，不同误差档、
    单项和组合误差用的都是同一个方向，只是大小不同，配对比较时只差在大小上。"""
    pos, rot = camera.current
    info = {}
    if calib.get("erot"):
        axis = unit(np.random.default_rng([*key, 1]))
        rot = _axis_rot(axis, calib["erot"]) @ rot
        info.update(rot_deg=calib["erot"], rot_axis=axis.round(4).tolist())
    if calib.get("etr"):
        step = unit(np.random.default_rng([*key, 2]))
        pos = pos + step * calib["etr"] / 100.0
        info.update(trans_cm=calib["etr"], trans_dir=step.round(4).tolist())
    return (pos, rot), info


def quat2axisangle(quat):
    quat = np.array(quat, float)
    quat[3] = min(1.0, max(-1.0, quat[3]))
    den = math.sqrt(1.0 - quat[3] * quat[3])
    if math.isclose(den, 0.0):
        return np.zeros(3)
    return quat[:3] * 2.0 * math.acos(quat[3]) / den


def resize_pad(img, size):
    """优先用 openpi 自己的函数；没有装 openpi_client 时（本机自检）用同样做法的替代。"""
    try:
        from openpi_client import image_tools
        return image_tools.convert_to_uint8(image_tools.resize_with_pad(img, size, size))
    except ImportError:
        pass
    from PIL import Image
    h, w = img.shape[:2]
    if (h, w) == (size, size):
        return img
    ratio = max(w / size, h / size)
    nw, nh = int(w / ratio), int(h / ratio)
    small = Image.fromarray(img).resize((nw, nh), resample=Image.BILINEAR)
    out = Image.new(small.mode, (size, size), 0)
    out.paste(small, ((size - nw) // 2, (size - nh) // 2))
    return np.asarray(out)


def episode_list(spec):
    """'5' -> 第 0 到 4 号回合；'10-14' -> 第 10 到 14 号（第八轮：没用过的初始状态）。"""
    m = re.fullmatch(r"(\d+)-(\d+)", str(spec))
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        assert lo <= hi, f"回合范围写反了：{spec}"
        return list(range(lo, hi + 1))
    return list(range(int(spec)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", required=True, choices=sorted(MAX_STEPS))
    ap.add_argument("--camera", default="nominal")
    ap.add_argument("--trials", default="5", help="每个任务的回合数 N（做第 0 到 N-1 号），或者回合编号的范围 a-b（含两端）")
    ap.add_argument("--tasks", default="all", help="all 或者逗号分开的任务编号")
    ap.add_argument("--shard", default="0/1", help="i/n：只做 任务编号 % n == i 的任务")
    ap.add_argument("--policy", default="remote", choices=["remote", "dummy"])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--replan", type=int, default=5)
    ap.add_argument("--resize", type=int, default=RESIZE,
                    help="发给策略的画面边长。OpenVLA-OFT 用 256：原图直接发，服务端按它自己的做法缩放和裁剪")
    ap.add_argument("--send-suite", action="store_true",
                    help="请求里带上任务集名（OpenVLA-OFT 按任务集选动作的反归一化统计量）")
    ap.add_argument("--wait", type=int, default=10)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--max-steps", type=int, default=0, help="只在自检时用：缩短回合")
    ap.add_argument("--tag", default="", help="写进每条记录，区分不同的模型或设置")
    ap.add_argument("--mode", default="base",
                    help="补救方式，可用 + 组合：base / plane / depth（视角校正）/ gate / gatelift / gateobs（接触门控）"
                         " / rN（原样重复）/ erotN etrN dnN dhN（depth 的标定误差和深度质量，见 parse_calib）"
                         " / blindA blindW（遮住第三人称或手腕画面）")
    ap.add_argument("--part", default="", help="记录文件名的最后一段，默认按 --shard 取")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    from libero.libero import benchmark, get_libero_path
    from libero.libero.envs import OffScreenRenderEnv
    from PIL import Image

    out = pathlib.Path(a.out)
    (out / "frames").mkdir(parents=True, exist_ok=True)
    shard_i, shard_n = map(int, a.shard.split("/"))
    episodes = episode_list(a.trials)
    name = f"{a.suite}__{a.camera}"
    modes = set(a.mode.split("+")) - {"base"}
    modes = {x for x in modes if not re.fullmatch(r"r\d+", x)}      # r2、r3…：不改任何东西，只是重复一遍
    calib = parse_calib([x for x in modes if CALIB.fullmatch(x)])
    blind = {x for x in modes if x in ("blindA", "blindW")}         # 遮住第三人称画面 / 手腕画面（换成全黑）
    dopt = modes & DEPTH_OPTS
    modes -= {x for x in modes if CALIB.fullmatch(x)} | blind | dopt
    assert modes <= {"plane", "depth", "gate", "gatelift", "gateobs"} and len(modes & {"plane", "depth"}) < 2 \
        and len(modes & {"gate", "gatelift", "gateobs"}) < 2 and len(blind) < 2, f"看不懂的 --mode：{a.mode}"
    assert not (calib or dopt) or "depth" in modes, "标定误差和深度选项（erot/etr/dn/dh/ds/dsc/sn/med/fill/mono/fzr）只和 depth 一起用"
    assert not ("dsc" in calib and "dscm" in calib) and not {"mono", "monoA"} <= dopt \
        and len(dopt & {"rw", "rwo", "fzr"}) < 2 and ("ref" not in dopt or dopt & {"rw", "rwo"}), f"看不懂的 --mode：{a.mode}"
    mono = None
    if dopt & {"mono", "monoA"}:
        url = os.environ.get("A100_DEPTH_URL", "")
        assert url, "单目深度需要深度服务：设置 A100_DEPTH_URL=主机:端口（run_pool.sh 会自动设置）"
        mono = MonoDepth(url)
    warp_kind = next(iter(modes & {"plane", "depth"}), None)
    gate_kind = {"gate": "check", "gatelift": "lift", "gateobs": "observe"}.get(
        next(iter(modes & {"gate", "gatelift", "gateobs"}), None))
    modes = set(a.mode.split("+")) - {"base"}
    if modes:
        a.tag = f"{a.tag}+{a.mode}"
    part = a.part or ((a.mode + "_") if modes else "") + f"w{shard_i}of{shard_n}"
    done = set()
    for f in out.glob(f"{name}__*.jsonl"):
        for line in f.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("error") is None and r.get("tag", "") == a.tag:
                    done.add((r["task_id"], r["episode"]))
    record = (out / f"{name}__{part}.jsonl").open("a")

    np.random.seed(a.seed)
    suite = benchmark.get_benchmark_dict()[a.suite]()
    ids = range(suite.n_tasks) if a.tasks == "all" else [int(x) for x in a.tasks.split(",")]
    ids = [i for i in ids if i % shard_n == shard_i]
    max_steps = a.max_steps or MAX_STEPS[a.suite]
    camera = Camera(parse_camera(a.camera))
    policy = None

    for task_id in ids:
        todo = [e for e in episodes if (task_id, e) not in done]
        if not todo:
            continue
        task = suite.get_task(task_id)
        bddl = pathlib.Path(get_libero_path("bddl_files")) / task.problem_folder / task.bddl_file
        init_file = pathlib.Path(get_libero_path("init_states")) / task.problem_folder / task.init_states_file
        if init_file.with_name(init_file.name + ".npy").exists():      # 本机预先转好的副本，不需要 torch
            inits = np.load(init_file.with_name(init_file.name + ".npy"))
        else:
            import torch
            inits = torch.load(init_file, weights_only=False)
        env = OffScreenRenderEnv(bddl_file_name=str(bddl), camera_heights=RENDER, camera_widths=RENDER,
                                 camera_depths=warp_kind == "depth")
        env.seed(a.seed)
        ref_img = None
        if dopt & {"fzr", "ref"}:
            # 参考图：训练视角下、同一任务最后一个初始状态（评测从不用到它）落稳后的画面
            env.reset()
            env.set_init_state(inits[len(inits) - 1])
            for _ in range(a.wait):
                ref_obs, _, _, _ = env.step(DUMMY_ACTION)
            ref_img = np.ascontiguousarray(ref_obs["agentview_image"][::-1])
        if policy is None:
            policy = Dummy() if a.policy == "dummy" else Remote(a.host, a.port)
        for episode in todo:
            start = time.time()
            row = dict(suite=a.suite, camera=a.camera, tag=a.tag, mode=a.mode, task_id=task_id, task=task.language,
                       episode=episode, success=False, steps=0, error=None)
            infer_s, calls = 0.0, 0
            try:
                env.reset()
                assert episode < len(inits), f"任务 {task_id} 只有 {len(inits)} 个初始状态，没有第 {episode} 号"
                env.set_init_state(inits[episode])
                row["camera_info"] = camera.apply(env)
                plan = collections.deque()
                diag = gate = None
                warp = None
                if warp_kind and (camera.params or calib.get("erot") or calib.get("etr")):
                    # 相机没动但标定有误差时也要校正：真机上并不知道相机其实没动
                    key = (a.seed, task_id, episode)
                    belief, row["calib"] = calib_belief(camera, calib, key)
                    rng = np.random.default_rng([*key, 3])        # 深度噪声和缺失
                    row["calib"].update(depth_noise_pct=calib.get("dn", 0.0), depth_holes_pct=calib.get("dh", 0.0))
                    if calib.get("sn"):
                        row["calib"].update(sensor_level=calib["sn"])
                    scale = 1 + (calib.get("dsc", 0.0) - calib.get("dscm", 0.0)) / 100
                    if dopt or "ds" in calib or scale != 1:
                        row["calib"].update(depth_smooth_pct=calib.get("ds", 0.0), depth_scale=round(scale, 4),
                                            depth_opts=sorted(dopt))
                    warp = Warp(env, camera, warp_kind, RENDER, belief=belief,
                                depth_noise=calib.get("dn", 0.0) / 100, holes=calib.get("dh", 0.0) / 100, rng=rng,
                                smooth=calib.get("ds", 0.0) / 100, scale=scale, median="med" in dopt,
                                fill="fill" in dopt, mono=mono, align="monoA" in dopt,
                                robust=next((x for x in ("rwo", "rw", "fzr") if x in dopt), False),
                                sensor=calib.get("sn", 0.0), ref=ref_img)
                t = 0
                while t < max_steps + a.wait:
                    if t < a.wait:           # 等物体落稳
                        obs, _, done_flag, _ = env.step(DUMMY_ACTION)
                        t += 1
                        if t == a.wait:
                            if gate_kind:
                                gate = Gate(env, gate_kind)
                            try:                 # 记录出错不能影响评测本身
                                diag = Diag(env)
                            except Exception as exc:
                                diag, row["diag_error"] = None, repr(exc)[:200]
                        continue
                    injected = bool(gate and gate.pending)
                    if not injected and not plan:
                        # 画面只在要推理的那一步才算（每 replan 步一次）：校正、单目深度都不白算
                        # 旋转 180 度，与训练数据的预处理一致
                        view = np.ascontiguousarray(obs["agentview_image"][::-1])        # 第 0 行在上
                        if warp:
                            view = warp(view, obs["agentview_depth"][::-1] if warp_kind == "depth" else None)
                        img = resize_pad(np.ascontiguousarray(view[:, ::-1]), a.resize)
                        wrist = resize_pad(np.ascontiguousarray(obs["robot0_eye_in_hand_image"][::-1, ::-1]), a.resize)
                        if "blindA" in blind:
                            img = np.zeros_like(img)
                        if "blindW" in blind:
                            wrist = np.zeros_like(wrist)
                        if t == a.wait and episode == 0:
                            Image.fromarray(img).save(
                                out / "frames" / f"{name}__{(a.mode + '__') if modes else ''}task{task_id}.png")
                        state = np.concatenate((obs["robot0_eef_pos"], quat2axisangle(obs["robot0_eef_quat"]),
                                                obs["robot0_gripper_qpos"]))
                        tic = time.time()
                        req = {"observation/image": img, "observation/wrist_image": wrist,
                               "observation/state": state, "prompt": str(task.language)}
                        if a.send_suite:
                            req["suite"] = a.suite
                        chunk = policy.infer(req)
                        infer_s += time.time() - tic
                        calls += 1
                        assert len(chunk) >= a.replan
                        plan.extend(chunk[:a.replan])
                    act = list(gate.pending.popleft()) if injected else np.asarray(plan.popleft()).tolist()
                    obs, _, done_flag, _ = env.step(act)
                    t += 1
                    if diag is not None:
                        try:
                            diag.step(t - a.wait, act)
                        except Exception as exc:
                            diag, row["diag_error"] = None, repr(exc)[:200]
                    if done_flag:
                        row["success"] = True
                        break
                    if gate and gate.update(t - a.wait, act, injected):
                        plan.clear()
                row["steps"] = t - a.wait
                if gate:
                    row["gate"] = gate.stats
                if diag is not None:
                    row["diag"] = diag.result()
                if warp is not None and warp_kind == "depth":
                    row["warp"] = warp.summary()
            except Exception as exc:        # 记下来，不当作失败回合计数
                row["error"] = f"{type(exc).__name__}: {exc}"[:500]
            row.update(seconds=round(time.time() - start, 1), infer_calls=calls,
                       infer_ms=round(1000 * infer_s / max(calls, 1), 1))
            record.write(json.dumps(row, ensure_ascii=False) + "\n")
            record.flush()
            print(f"{name} task {task_id} ep {episode}: "
                  f"{'ok' if row['success'] else 'fail'} {row['steps']} steps {row['seconds']}s"
                  + (f" ERROR {row['error']}" if row["error"] else ""), flush=True)
            if row["error"] and "策略服务" in row["error"]:
                raise SystemExit(row["error"])
        env.close()


if __name__ == "__main__":
    main()
