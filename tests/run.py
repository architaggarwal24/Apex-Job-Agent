"""
tests/run.py - run the test suite in several processes at once.

    python tests/run.py            every test file, one process per CPU core (at most 4)
    python tests/run.py --fast     skip the files that start a real browser (the pre-push hook uses this)
    python tests/run.py -j 2       choose the number of processes

The files are shared out by how long each one takes (the slow ones are listed below), so the
processes finish at about the same time. Each process runs its files with plain unittest and its
output is printed in one piece when it ends. The exit code is 0 only when every process passed.
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Seconds each slow file takes on one core (measured); every other file counts as 2.
WEIGHTS = {
    "test_runner_client": 48, "test_adapters": 22, "test_runner_agent": 24, "test_runner_tabs": 12,
    "test_runner": 7, "test_runner_bridge": 6, "test_autonomy": 6, "test_queue_worker": 4, "test_kits": 4,
}
# These start a real Chromium; --fast leaves them out.
BROWSER = {"test_runner_client", "test_adapters", "test_runner_agent", "test_runner_tabs", "test_formgym"}


def modules(fast: bool) -> list[str]:
    names = sorted(p.stem for p in (ROOT / "tests").glob("test_*.py"))
    return [n for n in names if not (fast and n in BROWSER)]


def split(names: list[str], jobs: int) -> list[list[str]]:
    """Longest first, each onto the lightest group so far."""
    groups = [[] for _ in range(jobs)]
    load = [0.0] * jobs
    for n in sorted(names, key=lambda n: -WEIGHTS.get(n, 2)):
        i = load.index(min(load))
        groups[i].append(n)
        load[i] += WEIGHTS.get(n, 2)
    return [g for g in groups if g]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("-j", "--jobs", type=int, default=min(4, os.cpu_count() or 2))
    ap.add_argument("--fast", action="store_true", help="skip the files that start a real browser")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):              # a Windows console cannot show every character the tests
        try:                                             # print (browser-use logs emoji): escape those, never crash
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError):
            pass

    groups = split(modules(args.fast), max(1, args.jobs))
    started = time.monotonic()
    procs = []
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}       # read back as UTF-8 below (Windows defaults to cp1252)
    for g in groups:
        out = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
        cmd = [sys.executable, "-m", "unittest", *[f"tests.{n}" for n in g]]
        procs.append((g, out, subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT)))

    ran, failed = 0, []
    for g, out, p in procs:
        code = p.wait()
        out.seek(0)
        text = out.read()
        out.close()
        m = re.search(r"^Ran (\d+) tests?", text, re.M)
        ran += int(m.group(1)) if m else 0
        if code != 0:
            failed.append(g)
            print(text)                       # the whole output of a failing process
        else:
            tail = [ln for ln in text.splitlines() if ln.startswith(("Ran ", "OK"))]
            print(f"[{', '.join(g[:3])}{', ...' if len(g) > 3 else ''}] {' '.join(tail)}")

    took = time.monotonic() - started
    if failed:
        print(f"\nFAILED: {len(failed)} of {len(groups)} processes ({ran} tests, {took:.0f} s)")
        return 1
    print(f"\nOK: {ran} tests in {len(groups)} processes, {took:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
