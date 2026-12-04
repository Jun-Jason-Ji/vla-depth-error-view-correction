"""单目深度服务：仿真进程发来彩色图，返回估计的深度（米，float32）。第五轮 mono / monoA 用。

    cd openpi && uv run --no-sync python a100/depth_server.py --port 8770          # 起服务（用显卡）
    cd openpi && uv run --no-sync python a100/depth_server.py --prefetch           # 只下载权重（不用显卡）
    python3 a100/depth_server.py --port 8770 --fake                                 # 本机自检：不用模型，返回假深度

跑在 openpi 已有的环境里（要 torch 和 transformers），不往任何环境里装东西；缺了就打印 DEPTH_SELFTEST FAIL 并退出，
run_pool.sh 会去掉计划里的单目深度那几行，其余照跑。

协议（只用标准库的 HTTP）：POST /depth，请求体是 H×W×3 的 uint8，请求头 X-H、X-W；返回 H×W 的 float32。
GET /healthz：自检通过后返回 200。多个请求同时到达时在显卡上排队，一次算一张（小模型，一张几毫秒）。
"""
import argparse
import http.server
import os
import sys
import threading
import time

import numpy as np

MODEL_ID = "depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf"
# 权重优先用包里带的本地副本（models/ 下，服务器连镜像站下载时被重置过）；没有才去下载
_LOCAL = os.path.join(os.environ.get("A100_WORK", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                      "models", MODEL_ID.split("/")[1])
MODEL = os.environ.get("A100_DEPTH_MODEL") or (_LOCAL if os.path.isfile(os.path.join(_LOCAL, "model.safetensors")) else MODEL_ID)


class Fake:
    """假模型：深度 = 1 米加一点随图像亮度变化，只用来检查协议和对齐代码。"""
    device = "cpu"

    def prep(self, rgb):
        return rgb

    def run(self, x, shape):
        return (1.0 + 0.1 * x.mean(-1) / 255.0).astype(np.float32)

    def __call__(self, rgb):
        return self.run(self.prep(rgb), rgb.shape[:2])


class Model:
    def __init__(self):
        import torch
        from transformers import AutoImageProcessor, AutoModelForDepthEstimation
        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.proc = AutoImageProcessor.from_pretrained(MODEL)
        self.net = AutoModelForDepthEstimation.from_pretrained(MODEL).to(self.device).eval()

    def prep(self, rgb):
        """CPU 上的预处理（缩放、归一化），可以多个请求同时做。"""
        return self.proc(images=rgb, return_tensors="pt")

    def run(self, x, shape):
        """显卡上的前向，一次一个。"""
        torch = self.torch
        with torch.inference_mode():
            d = self.net(**x.to(self.device)).predicted_depth    # (1, h', w')
            d = torch.nn.functional.interpolate(d[:, None], size=shape, mode="bicubic", align_corners=False)
            return d[0, 0].float().clamp_min(1e-3).cpu().numpy().astype(np.float32)

    def __call__(self, rgb):
        return self.run(self.prep(rgb), rgb.shape[:2])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--prefetch", action="store_true")
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")     # 输出里有中文，不能因为终端编码让自检失败

    if a.prefetch:
        if os.path.isdir(MODEL):
            print(f"DEPTH_PREFETCH OK 本地权重 {MODEL}", flush=True)
            return
        from huggingface_hub import snapshot_download
        path = snapshot_download(MODEL)
        print(f"DEPTH_PREFETCH OK {MODEL} -> {path}", flush=True)
        return

    try:
        model = Fake() if a.fake else Model()
        img = (np.random.default_rng(0).random((256, 256, 3)) * 255).astype(np.uint8)
        model(img)                                              # 第一次较慢（加载、编译），不计时
        tic = time.time()
        for _ in range(5):
            d = model(img)
        ms = 1000 * (time.time() - tic) / 5
        assert d.shape == (256, 256) and np.isfinite(d).all() and d.min() > 0, "深度输出不对"
        mem = ""
        if not a.fake and model.device == "cuda":
            mem = f"，显存 {model.torch.cuda.max_memory_reserved() / 2**20:.0f} MiB"
        print(f"DEPTH_SELFTEST OK model={'fake' if a.fake else MODEL} device={model.device} "
              f"{ms:.1f} ms/张 深度范围 {d.min():.2f}–{d.max():.2f} m{mem}", flush=True)
    except Exception as exc:
        print(f"DEPTH_SELFTEST FAIL {type(exc).__name__}: {exc}", flush=True)
        sys.exit(5)

    lock = threading.Lock()
    count = [0, 0.0]

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _send(self, code, body, ctype="application/octet-stream"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/healthz":
                self._send(200, b"ok", "text/plain")
            else:
                self._send(404, b"", "text/plain")

        def do_POST(self):
            try:
                h, w = int(self.headers["X-H"]), int(self.headers["X-W"])
                n = int(self.headers["Content-Length"])
                assert n == h * w * 3 and 0 < h <= 2048 and 0 < w <= 2048, "图像大小不对"
                rgb = np.frombuffer(self.rfile.read(n), np.uint8).reshape(h, w, 3)
                tic = time.time()
                x = model.prep(rgb)
                with lock:
                    d = model.run(x, rgb.shape[:2])
                    count[0] += 1
                    count[1] += time.time() - tic
                    if count[0] % 5000 == 0:
                        print(f"[depth {time.strftime('%F %T')}] 已算 {count[0]} 张，平均 {1000 * count[1] / count[0]:.1f} ms",
                              flush=True)
                self._send(200, np.ascontiguousarray(d, np.float32).tobytes())
            except Exception as exc:
                self._send(500, f"{type(exc).__name__}: {exc}".encode("utf-8"), "text/plain")

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    srv.daemon_threads = True
    print(f"DEPTH_READY port={a.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
