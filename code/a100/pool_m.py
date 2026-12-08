"""并发调度：把评测计划拆成“一个任务集 × 一种相机 × 一种补救方式 × 一个任务”的小单元，
同时跑很多个仿真进程，推理请求轮流发给几个策略服务。只用标准库。

    python3 pool.py --plan a100/eval_plan.txt a100/eval_plan2.txt --ports 8765,8766

计划文件每行：任务集  相机  每个任务的回合数（或回合编号范围 a-b）  [补救方式，默认 base]
已经有记录的回合不会重做（包括旧的顺序脚本留下的记录），中断后重跑同一条命令接着做。
"""
import argparse
import collections
import glob
import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--plan", nargs="+", required=True)
ap.add_argument("--ports", required=True)
ap.add_argument("--jobs", type=int, default=0, help="同时跑的仿真进程数，0 = 按 CPU 核数自动定")
ap.add_argument("--tag", default="pi05_libero")
ap.add_argument("--per-server", type=int, default=14, help="每个策略服务最多带几个仿真进程")
ap.add_argument("--work", default=os.environ.get("A100_WORK", "."))
ap.add_argument("--extra", default=os.environ.get("A100_EVAL_EXTRA", ""))
a = ap.parse_args()

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(a.work, "results", "eval")
LOGS = os.path.join(a.work, "logs", "eval")
os.makedirs(OUT, exist_ok=True)
os.makedirs(LOGS, exist_ok=True)
ports = [int(p) for p in a.ports.split(",")]
cores = os.cpu_count() or 8
jobs_n = a.jobs or min(a.per_server * len(ports), max(6, cores - 6))
N_TASKS = collections.defaultdict(lambda: 10, libero_90=90)


def say(msg):
    print(f"[pool {time.strftime('%F %T')}] {msg}", flush=True)


def status(state, detail):
    tmp = os.path.join(a.work, "STATUS.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"state": state, "detail": detail, "updated_at": time.strftime("%F %T")}, f, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, os.path.join(a.work, "STATUS.json"))


def full_tag(mode):
    return a.tag if mode == "base" else f"{a.tag}+{mode}"


def done_episodes():
    """(完整标签, 任务集, 相机, 任务) -> 已有有效记录的回合编号"""
    got = collections.defaultdict(set)
    for path in glob.glob(os.path.join(OUT, "*.jsonl")):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue                    # 正在写的半行
                if r.get("error") is None:
                    got[(r.get("tag", ""), r["suite"], r["camera"], r["task_id"])].add(r["episode"])
    return got


units = []
for plan in a.plan:
    for line in open(plan, encoding="utf-8"):
        f = line.split("#")[0].split()
        if not f:
            continue
        suite, camera, trials, mode = f[0], f[1], f[2], (f[3] if len(f) > 3 else "base")
        tasks = [int(x) for x in f[4].split(",")] if len(f) > 4 else range(N_TASKS[suite])
        for task in tasks:
            units.append(dict(suite=suite, camera=camera, trials=trials, mode=mode, task=task))


def episode_set(spec):
    """和 libero_eval.py 的 episode_list 一致：'5' -> 0..4，'10-14' -> 10..14。"""
    if "-" in spec:
        lo, hi = map(int, spec.split("-"))
        assert lo <= hi, f"回合范围写反了：{spec}"
        return set(range(lo, hi + 1))
    return set(range(int(spec)))


def missing(u, got):
    have = got.get((full_tag(u["mode"]), u["suite"], u["camera"], u["task"]), set())
    return len(episode_set(u["trials"]) - have)


got = done_episodes()
todo = [u for u in units if missing(u, got) > 0]
episodes = sum(missing(u, got) for u in todo)
say(f"CPU {cores} 核，同时跑 {jobs_n} 个仿真进程，策略服务端口 {ports}")
say(f"计划共 {len(units)} 个单元，已完成 {len(units) - len(todo)}，这次要做 {len(todo)} 个单元、{episodes} 个回合")

if os.environ.get("X_DRY"):
    raise SystemExit(0)
work = queue.Queue()
for u in todo:
    work.put(u)
slots = queue.Queue()
for i in range(jobs_n):
    slots.put(i)
lock = threading.Lock()
finished, failed, running = [], [], set()


def healthy(port):
    try:
        return urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=5).status == 200
    except Exception:
        return False


MEM_FRAC = float(os.environ.get("A100_MEM_FRAC", "0.75"))


def mem_state():
    """(容器内存上限, 进程实际占用 anon) 字节；读不到就返回 None。页缓存可回收，不算在内。
    11-29：56 个仿真进程把 64 GiB 的容器撑满，内核杀掉了推理服务（oom_kill 2）。"""
    try:
        cap = open("/sys/fs/cgroup/memory.max").read().strip()
        if cap == "max":
            return None
        stat = dict(line.split() for line in open("/sys/fs/cgroup/memory.stat"))
        return int(cap), int(stat["anon"])
    except (OSError, KeyError, ValueError):
        return None


def wait_memory(key):
    """新开一个仿真进程前：占用加上一个进程的估计量要低于上限的 MEM_FRAC，否则等别的进程结束。"""
    waited = 0
    while True:
        m = mem_state()
        if m is None:
            return
        cap, anon = m
        with lock:
            others = len(running) - 1                 # 自己已经算进 running 了
        if others <= 0:                               # 没有别的仿真进程可等，等也没用
            return
        per = max(anon / others, 1.5e9)               # 偏大估计：服务的内存也摊进去了
        if anon + per < MEM_FRAC * cap:
            return
        if waited % 60 == 0:
            say(f"内存占用 {anon / 2**30:.0f}/{cap / 2**30:.0f} GiB，{key} 等别的进程结束再开")
        time.sleep(5)
        waited += 5


def run_unit(u, slot):
    name = f"{u['suite']}__{u['camera']}"
    part = ("" if u["mode"] == "base" else u["mode"] + "_") + f"t{u['task']}"
    log = os.path.join(LOGS, f"{name}__{part}.log")
    for attempt in range(2):
        port = ports[(slot + attempt) % len(ports)]
        for _ in range(60):                     # 服务暂时不通就等一等（最多 10 分钟）
            if healthy(port):
                break
            time.sleep(10)
        cmd = ["bash", os.path.join(HERE, "sim_py.sh"), os.path.join(HERE, "libero_eval_m.py"),
               "--suite", u["suite"], "--camera", u["camera"], "--trials", u["trials"],
               "--tasks", str(u["task"]), "--port", str(port), "--tag", a.tag, "--mode", u["mode"],
               "--part", part, "--out", OUT] + a.extra.split()
        with open(log, "a", encoding="utf-8") as f:
            rc = subprocess.call(cmd, stdout=f, stderr=subprocess.STDOUT)
        if rc == 0 and missing(u, done_episodes_for(u)) == 0:
            return True
    return False


def done_episodes_for(u):
    got = collections.defaultdict(set)
    for path in glob.glob(os.path.join(OUT, f"{u['suite']}__{u['camera']}__*.jsonl")):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("error") is None:
                    got[(r.get("tag", ""), r["suite"], r["camera"], r["task_id"])].add(r["episode"])
    return got


def worker():
    while True:
        try:
            u = work.get_nowait()
        except queue.Empty:
            return
        slot = slots.get()
        key = f"{u['suite']} {u['camera']} {u['mode']} t{u['task']}"
        with lock:
            running.add(key)
        ok = False
        try:
            wait_memory(key)
            ok = run_unit(u, slot)
        except Exception as exc:               # 调度本身出错也不能让整个池子停下
            say(f"{key} 调度出错：{exc!r}")
        with lock:
            running.discard(key)
            (finished if ok else failed).append(key)
        if not ok:
            say(f"没有做完：{key}")
        slots.put(slot)


threads = [threading.Thread(target=worker, daemon=True) for _ in range(jobs_n)]
start = time.time()
for t in threads:
    t.start()
    time.sleep(0.5)                             # 错开启动，避免同时编译缓存
last = 0
dead = 0
while any(t.is_alive() for t in threads):
    time.sleep(5)
    dead = 0 if any(healthy(p) for p in ports) else dead + 1
    if dead >= 24:                              # 所有策略服务连续 2 分钟不通：别空等，交给 run_pool.sh 处理
        say("所有策略服务都不通，停止调度")
        subprocess.call(["pkill", "-f", "a100/libero_eval_m.py"])
        os._exit(3)
    if time.time() - last >= 60:
        last = time.time()
        with lock:
            n_ok, n_bad, n_run = len(finished), len(failed), len(running)
            cur = sorted(running)[:1]
        mins = (time.time() - start) / 60
        eta = f"，按目前速度还要约 {mins / n_ok * (len(todo) - n_ok - n_bad) / 60:.1f} 小时" if n_ok >= jobs_n else ""
        m = mem_state()
        memtxt = f"，内存 {m[1] / 2**30:.0f}/{m[0] / 2**30:.0f} GiB" if m else ""
        msg = f"单元 {n_ok}/{len(todo)} 完成，{n_run} 个在跑，{n_bad} 个失败，已用 {mins:.0f} 分钟{eta}{memtxt}"
        status("EVAL", msg + (f"；例如正在跑 {cur[0]}" if cur else ""))
        say(msg)
say(f"结束：完成 {len(finished)}，失败 {len(failed)}，用时 {(time.time() - start) / 60:.0f} 分钟")
for key in failed[:40]:
    say(f"  失败 {key}")
sys.exit(1 if failed else 0)
