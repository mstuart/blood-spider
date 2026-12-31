"""Collect Linux wait4 counters without inheriting the fixture server's memory footprint."""

import json
import os
import sys
from time import perf_counter_ns


def main():
    start = perf_counter_ns()
    pid = os.posix_spawn(sys.argv[1], sys.argv[1:], os.environ)
    _, status, usage = os.wait4(pid, 0)
    elapsed = perf_counter_ns() - start
    if status:
        raise SystemExit(os.waitstatus_to_exitcode(status))
    print(json.dumps({
        "ms": elapsed / 1e6,
        "start_ns": start,
        "cpu_ms": (usage.ru_utime + usage.ru_stime) * 1000,
        "rss_kib": usage.ru_maxrss,
        "faults": usage.ru_minflt,
    }), file=sys.stderr)


if __name__ == "__main__":
    main()
