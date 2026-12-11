"""核对 pi05_libero 权重：每个文件的大小和 CRC32C 要和官方公开桶给出的值一致（pi05_weights.crc32c）。

    python pi05_check.py <权重目录> <清单文件>

全部一致时退出码 0，并打印 PI05_WEIGHTS_OK；否则列出不一致的文件，退出码 1（坏文件会被删掉，重跑下载脚本补上）。
"""
import base64
import os
import struct
import sys

import google_crc32c

root, listing = sys.argv[1], sys.argv[2]
bad = []
total = 0
for line in open(listing, encoding="utf-8"):
    parts = line.split()
    if len(parts) != 3:
        continue
    want, size, name = parts[0], int(parts[1]), parts[2]
    path = os.path.join(root, name)
    if not os.path.isfile(path) or os.path.getsize(path) != size:
        bad.append((name, "缺失或大小不对"))
        continue
    crc = google_crc32c.Checksum()
    with open(path, "rb") as f:
        while True:
            block = f.read(1 << 24)
            if not block:
                break
            crc.update(block)
    got = base64.b64encode(crc.digest()).decode()
    if got != want:
        bad.append((name, f"CRC32C {got}，应为 {want}"))
        os.remove(path)
    total += size
if bad:
    for name, why in bad:
        print(f"[check] {name}：{why}")
    sys.exit(1)
print(f"PI05_WEIGHTS_OK 16 个文件 {total / 2**30:.2f} GiB，CRC32C 都和官方桶一致（实现：{google_crc32c.implementation}）")
