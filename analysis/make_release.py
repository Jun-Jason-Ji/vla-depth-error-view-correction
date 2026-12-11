"""Build the public release folder of the VLA view-correction paper (2026-12-04).

    python -I vla_analysis/make_release.py <out dir>

Copies code, sealed plans, analysis scripts and reports, the per-episode records (results/eval/*.jsonl only; the
archives' server logs contain machine paths and are left out) and the paper sources. Rerun after the OFT round-8
archive is added to raw_results (RECORD_ARCHIVES below) and after the manuscript freeze.
"""
import hashlib
import json
import re
import shutil
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]                       # world_model_pilot_2026-11-22
AN = ROOT / "vla_analysis"
OUT = Path(sys.argv[1]).resolve()
RECORD_ARCHIVES = {                                               # newest cumulative archive per server
    "a100_pi05": AN / "raw_results/ur5_vla_results_20261207_163707.tar.gz",
    "v100_oft": AN / "raw_results/ur5_vla_results_v100_20261209_070412.tar.gz",
    "v100_pi05": AN / "raw_results/ur5_vla_results_v100pi05_20261209_213104.tar.gz",   # pi0.5 round 12, run on the V100
    "r13": AN / "raw_results/ur5_vla_results_r13_20261211_150848.tar.gz",              # work_pi05/ and work_oft/
    "actdev": AN / "raw_results/ur5_vla_results_actdev_20261210_100618.tar.gz",        # work_oft/ and work_pi05/
}
A100_R6, A100_R9 = "ur5_vla_results_20261130_190811.tar.gz", "ur5_vla_results_20261202_182640.tar.gz"
V100_R7, V100_R9 = "ur5_vla_results_v100_20261203_100304.tar.gz", "ur5_vla_results_v100_20261204_050544.tar.gz"
A100_R10, V100_R8 = "ur5_vla_results_20261204_155050.tar.gz", "ur5_vla_results_v100_20261205_093231.tar.gz"
V100_R10 = "ur5_vla_results_v100_20261205_211419.tar.gz"
A100_R11, V100_R11 = "ur5_vla_results_20261207_163707.tar.gz", "ur5_vla_results_v100_20261207_103103.tar.gz"
V100_R12, V100PI05_R12 = "ur5_vla_results_v100_20261209_070412.tar.gz", "ur5_vla_results_v100pi05_20261209_213104.tar.gz"
R13, ACTDEV = "ur5_vla_results_r13_20261211_150848.tar.gz", "ur5_vla_results_actdev_20261210_100618.tar.gz"
SNAPSHOTS = {                                                     # the archive(s) each shipped report was computed from
    "round6": {"a100_pi05": A100_R6},
    "round7": {"a100_pi05": A100_R9, "v100_oft": V100_R7},
    "round8": {"a100_pi05": A100_R9, "v100_oft": V100_R8},
    "round9": {"a100_pi05": A100_R9, "v100_oft": V100_R9},
    "round10": {"a100_pi05": A100_R10, "v100_oft": V100_R10},
    "round11": {"a100_pi05": A100_R11, "v100_oft": V100_R11},
    "round12": {"a100_pi05": A100_R11, "v100_oft": V100_R12, "v100_pi05": V100PI05_R12},
    "round13": {"r13": R13, "a100_pi05": A100_R11, "v100_oft": V100_R12, "v100_pi05": V100PI05_R12},   # r13 first, the others are --ref
    "actdev": {"actdev": ACTDEV, "v100_oft": V100_R12, "v100_pi05": V100PI05_R12},
}
CODE = {
    "code/a100": ROOT / "UR5真机实验包/code/a100_openpi/ur5_vla_bundle_20261127/a100",
    "code/v100": ROOT / "UR5真机实验包/code/v100_r7/ur5_vla_v100_r7/v100",
    "code/v100_pi05": ROOT / "UR5真机实验包/code/v100_pi05/ur5_vla_v100_pi05/v100",
    "code/r13": ROOT / "UR5真机实验包/code/r13/ur5_vla_r13",
    "code/actdev": ROOT / "UR5真机实验包/code/actdev/ur5_vla_actdev",
}
ANALYSIS = ["round3.py", "round4.py", "round5.py", "round6.py", "round7.py", "round8.py", "round9.py", "round10.py", "round10_levels.py", "round10_levels.md",
            "make_round10.py", "libero_plus_camera_variants.json", "p4_capture.py", "p4_scene.py", "warp_timing.py", "warp_timing.json",
            "round8_plan.json", "round9_plan.json", "round8_SEAL.sha256", "round9_SEAL.sha256", "round11.py", "round11_plan.json",
            "round11_SEAL.sha256", "make_round11.py", "round8_deviations.md",
            "paper_tables.py", "audit_2026-12-01_load.py", "audit_2026-12-01_stats.py",
            "oft_yaw60_diag_20261203.py", "oft_yaw60_diag_summary.py", "fzr_diag_20261203.py", "make_release.py",
            "release_verify.py",
            "round12.py", "round12_plan.json", "round12_SEAL.sha256", "make_round12.py", "round12_selftest.py",
            "round12_report.md", "round12_summary.json", "round12_report_OFTonly_20261209.md", "round12_summary_OFTonly_20261209.json",
            "round13.py", "round13_plan.json", "round13_SEAL.sha256", "make_round13.py", "round13_report.md", "round13_summary.json",
            "review_reanalysis_20261207.py", "review_reanalysis_20261207.md", "review_reanalysis_20261207.json"]
ANALYSIS += [f"round{i}_report.md" for i in range(3, 12)] + [f"round{i}_summary.json" for i in range(3, 12)]
DIRS = ["image_diag_20261130", "oft_yaw60_diag_20261203", "oft_yaw60_diag_late", "oft_yaw60_closedloop",
        "fzr_diag_20261203", "actdev_20261209", "model_20261208"]
WRONGPIX = ["wrongpix.py", "frozen_test.py", "frozen_test.json", "jobs.py", "jobs.txt", "run.sh"]   # + out/*.jsonl (frames not shipped)
PRIVATE = re.compile(r"(?:/mnt/c/|C:[\\/])Users[\\/][^\\/]+[\\/]Documents[\\/]xwechat_files[\\/][^\\/]+[\\/]msg[\\/]file[\\/]\d{4}-\d\d[\\/]"
                     r"|(?:/mnt/[a-z]/|[A-Za-z]:[\\/])research[\\/]the_world[\\/]world_model_pilot_2026-11-22[\\/]")
SCRATCH = re.compile(r"(?:/mnt/c/|C:[\\/])Users[\\/][^\\/]+[\\/]AppData[\\/]Local[\\/]Temp[\\/]claude[\\/][^\\/]+[\\/][^\\/]+[\\/]scratchpad[\\/]")
SKIP = ("__pycache__", ".pyc", "memtest.py", "server.log", "_run.log")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rel(member):
    """Record path inside its folder: the file name, under work_<part>/ for archives that hold two parts."""
    parts = Path(member).parts
    return (parts[0] + "/" if parts[0].startswith("work_") else "") + parts[-1]


def copytree(src, dst):
    for p in sorted(src.rglob("*")):
        if p.is_file() and not any(s in str(p) for s in SKIP):
            q = dst / p.relative_to(src)
            q.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, q)


def main():
    for sub in ("code", "analysis", "records", "paper"):
        shutil.rmtree(OUT / sub, ignore_errors=True)
    for dst, src in CODE.items():
        copytree(src, OUT / dst)
    (OUT / "analysis").mkdir(parents=True)
    for n in ANALYSIS:
        shutil.copy2(AN / n, OUT / "analysis" / n)
    for d in DIRS:
        copytree(AN / d, OUT / "analysis" / d)
    copytree(ROOT / "p4_capture/out_scale0996", OUT / "analysis/p4_capture_out")   # real-LiDAR check at the measured board size (54.8 mm squares): outputs only
    wp = OUT / "analysis/wrongpix_20261209"
    (wp / "out").mkdir(parents=True)
    for n in WRONGPIX:
        shutil.copy2(AN / "wrongpix_20261209" / n, wp / n)
    for p in sorted((AN / "wrongpix_20261209/out").glob("*.jsonl")):
        shutil.copy2(p, wp / "out" / p.name)
    for p in (OUT / "analysis").rglob("*"):                        # local paths in reports and logs -> file names
        if p.is_file() and p.suffix in (".md", ".sh", ".log", ".txt", ".json", ".jsonl"):
            s = p.read_text(encoding="utf-8", errors="strict")
            s2 = PRIVATE.sub("", s).replace("/mnt/e/research/the_world/world_model_pilot_2026-11-22/", "")
            s2 = SCRATCH.sub("<scratch>/", s2)
            if s2 != s:
                p.write_text(s2, encoding="utf-8")
    src_lines = []
    for name, arc in RECORD_ARCHIVES.items():
        dst = OUT / "records" / name
        n = 0
        with tarfile.open(arc) as t:
            for m in t.getmembers():
                if m.isfile() and m.name.endswith(".jsonl") and "results/eval/" in m.name and ".." not in m.name:
                    q = dst / rel(m.name)
                    q.parent.mkdir(parents=True, exist_ok=True)
                    q.write_bytes(t.extractfile(m).read())
                    n += 1
        src_lines.append(f"{name}: {n} files from {arc.name} (sha256 {sha(arc)})")
    (OUT / "records" / "SOURCES.txt").write_text("\n".join(src_lines) + "\n", encoding="utf-8")
    # Record files only grow by appended lines (checked 2026-12-04), so the records a report saw are byte prefixes of
    # the shipped files. snapshots.json gives, per round, the byte length of every file in the archive it was run on.
    snaps = {}
    for rnd, srcs in SNAPSHOTS.items():
        snaps[rnd] = {}
        for name, arc in srcs.items():
            with tarfile.open(AN / "raw_results" / arc) as t:
                snaps[rnd][name] = {"archive": arc, "files": {rel(m.name): m.size for m in t.getmembers()
                                    if m.isfile() and m.name.endswith(".jsonl") and "results/eval/" in m.name}}
            for f, n in snaps[rnd][name]["files"].items():
                full = (OUT / "records" / name / f).read_bytes()
                assert len(full) >= n, (rnd, name, f)
    (OUT / "records" / "snapshots.json").write_text(json.dumps(snaps, indent=0, sort_keys=True), encoding="utf-8")
    paper = ROOT / "paper_vla_eaai"
    (OUT / "paper" / "figures").mkdir(parents=True)
    for n in ("main.tex", "references.bib", "elsarticle.cls", "elsarticle-harv.bst", "main.pdf"):
        shutil.copy2(paper / n, OUT / "paper" / n)
    for n in ("fig_mechanism.pdf", "fig_real_lidar.pdf", "fig_warps.pdf", "make_fig_warps.py", "make_fig_real_lidar.py"):
        shutil.copy2(paper / "figures" / n, OUT / "paper/figures" / n)
    shutil.copy2(AN / "release_verify.py", OUT / "verify.py")
    for n in ("README.md", "LICENSE", ".gitignore", "CITATION.cff", ".zenodo.json"):
        if (AN / "release_files" / n).exists():
            shutil.copy2(AN / "release_files" / n, OUT / n)
    files = sorted(p for p in OUT.rglob("*") if p.is_file() and ".git" not in p.parts and p.name != "SHA256SUMS.txt")
    (OUT / "SHA256SUMS.txt").write_text("".join(f"{sha(p)}  {p.relative_to(OUT).as_posix()}\n" for p in files),
                                        encoding="utf-8")
    print(len(files), "files;", "\n".join(src_lines))


if __name__ == "__main__":
    main()
