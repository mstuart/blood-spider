"""Time full review commands on this checkout's MIT examples. No network or packages."""

import hashlib
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from time import perf_counter_ns


ROOT = Path(__file__).resolve().parents[2]


def measure(binary):
    files = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "examples").glob("*.html"))
    if len(files) <= 8:
        raise ValueError("Expected more examples than the review budget")
    env = dict(os.environ, SPIDER_BIN=str(binary.resolve(strict=True)))
    times = {"once": [], "persistent": []}
    reference = None
    for pair in range(9):
        for mode in (times if pair % 2 else reversed(times)):
            options = ["--persistent"] if mode == "persistent" else []
            args = [sys.executable, "-IBS", "examples/review_articles.py", "--budget", "8",
                    *options, *files]
            start = perf_counter_ns()
            run = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, timeout=60)
            duration = perf_counter_ns() - start
            if run.returncode not in (0, 1):
                raise RuntimeError(run.stderr.decode(errors="replace"))
            output = (run.returncode, run.stdout, run.stderr)
            if reference is None:
                reference = output
            if output != reference or len(run.stdout.splitlines()) != 8:
                raise ValueError("Review results, diagnostics or exit status changed")
            if pair:  # Discard one warmup pair.
                times[mode].append(duration)
    return {
        "python": platform.python_version(),
        "system": platform.system(),
        "arch": platform.machine(),
        "binary": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "inputs": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in files},
        "exit": reference[0],
        "stdout_sha256": hashlib.sha256(reference[1]).hexdigest(),
        "stderr": reference[2].decode(),
        "ns": times,
        "median_ms": {k: median(v) / 1e6 for k, v in times.items()},
    }


if __name__ == "__main__":
    print(json.dumps(measure(Path(sys.argv[1])), indent=2))
