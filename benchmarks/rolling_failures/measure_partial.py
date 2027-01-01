"""Collect wait4 counters or sample memory for a client expected to exit 1."""

import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns as clock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sustained_peer"))
from monitor import sample


if __name__ == "__main__":
    block, *cmd = sys.argv[1:]
    start = clock()
    pid = os.posix_spawn(cmd[0], cmd, os.environ)
    try:
        if block == "memory":
            samples = sample(pid, start, "--https-pool" in cmd)
    finally:
        _, status, usage = os.wait4(pid, 0)
    stats = dict(start_ns=start, ms=(clock() - start) / 1e6, exit=os.waitstatus_to_exitcode(status))
    if block == "memory":
        stats.update(samples=samples)
    else:
        stats.update(cpu_ms=(usage.ru_utime + usage.ru_stime) * 1000, rss_kib=usage.ru_maxrss)
    print(json.dumps(stats), file=sys.stderr)
