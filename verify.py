"""Recompute the analysis rounds from the per-episode records and compare with the shipped summaries.

    python -I verify.py

1. Every file is checked against SHA256SUMS.txt.
2. For each round in records/snapshots.json, the records that round's report was computed from are rebuilt as byte
   prefixes of the shipped record files (the files only grow by appended lines), analysis/roundN.py is run on them in
   a scratch copy of analysis/, and its roundN_summary.json is compared field by field with the shipped one (numbers
   to 1e-9; the entry naming the input paths is ignored).
Rounds 3-5 were computed from earlier archives that were not retained, so they are listed but not re-derived; the
paper's task-level numbers for those studies are recomputed by analysis/audit_2026-12-01_*.py and paper_tables.py.
Needs numpy and scipy. Scratch files go to ./_verify_tmp.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = HERE / "_verify_tmp"


def same(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        bad = []
        for k in set(a) | set(b):
            if k in ("sources", "source"):
                continue
            if k not in a or k not in b:
                bad.append(f"{path}/{k}: missing")
            else:
                bad += same(a[k], b[k], f"{path}/{k}")
        return bad
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} vs {len(b)}"]
        return [x for i, (u, v) in enumerate(zip(a, b)) for x in same(u, v, f"{path}[{i}]")]
    if isinstance(a, float) or isinstance(b, float):
        return [] if a is not None and b is not None and abs(a - b) <= 1e-9 * max(1, abs(a)) else [f"{path}: {a} vs {b}"]
    return [] if a == b else [f"{path}: {a!r} vs {b!r}"]


def main():
    ok = True
    for line in (HERE / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        h, name = line.split("  ", 1)
        if hashlib.sha256((HERE / name).read_bytes()).hexdigest() != h:
            print("CHECKSUM MISMATCH", name)
            ok = False
    print("checksums", "ok" if ok else "FAILED")
    snaps = json.loads((HERE / "records" / "snapshots.json").read_text(encoding="utf-8"))
    for n in range(3, 11):
        rnd = f"round{n}"
        if rnd not in snaps:
            print(f"{rnd}: not re-derived (its source archive was not retained)")
            continue
        shutil.rmtree(TMP, ignore_errors=True)
        work, srcs = TMP / "analysis", []
        work.mkdir(parents=True)
        for p in (HERE / "analysis").glob("*.*"):
            shutil.copy2(p, work / p.name)
        (work / f"{rnd}_summary.json").unlink()
        for name, snap in snaps[rnd].items():
            d = TMP / "records" / name
            d.mkdir(parents=True)
            for f, nbytes in snap["files"].items():
                (d / f).write_bytes((HERE / "records" / name / f).read_bytes()[:nbytes])
            srcs.append(str(d))
        r = subprocess.run([sys.executable, "-X", "utf8", "-I", str(work / f"{rnd}.py"), *srcs],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        new = work / f"{rnd}_summary.json"
        if r.returncode or not new.exists():
            print(f"{rnd}: FAILED to run\n{r.stderr[-2000:]}")
            ok = False
            continue
        diff = same(json.loads((HERE / "analysis" / f"{rnd}_summary.json").read_text(encoding="utf-8")),
                    json.loads(new.read_text(encoding="utf-8")))
        src = ", ".join(s["archive"] for s in snaps[rnd].values())
        print(f"{rnd}:", f"reproduced from {src}" if not diff else f"{len(diff)} differences, e.g. {diff[:3]}")
        ok &= not diff
    shutil.rmtree(TMP, ignore_errors=True)
    print("ALL OK" if ok else "SOME CHECKS FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
