"""Time a Spider process and sample its anonymous pages while the helper lives."""

import json
import os
from pathlib import Path
import select
import sys
from time import clock_gettime_ns, perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "secure_frames"))
from clock import INTERVAL_MS, peak


def resident(cli):
    fields = {}
    with (cli / "smaps_rollup").open() as stream:
        for line in stream:
            key, _, value = line.partition(":")
            if key in {"Rss", "Anonymous"}:
                fields[key] = int(value.split()[0])
    if not fields:
        raise ProcessLookupError("process exited")
    return fields["Rss"], fields["Anonymous"]


def measure(cmd):
    marker = Path(os.environ["SPIDER_MEASURE_PID"])
    marker.write_text("")
    start = perf_counter_ns()
    pid = os.posix_spawn(cmd[0], cmd, os.environ)
    fd = os.pidfd_open(pid)
    wake = select.poll()
    wake.register(fd, select.POLLIN)
    cli = Path("/proc") / str(pid)
    helper = None
    trace = []
    cli_peak = pool_peak = 0
    while not wake.poll(INTERVAL_MS):
        if helper is None:
            worker = marker.read_text().strip()
            if not worker.isdecimal():
                continue
            helper = cli.parent / worker
        try:
            rss, anon = resident(cli)
            a = peak(cli, os.getpid())
            b = peak(helper, pid)
        except (FileNotFoundError, ProcessLookupError):
            continue
        cli_peak, pool_peak = max(cli_peak, a), max(pool_peak, b)
        trace.append([perf_counter_ns() - start, rss, anon])
    elapsed = perf_counter_ns() - start
    os.close(fd)
    # Same Linux process CPU clock and wait4 accounting as secure_frames/clock.py.
    cli_ns = clock_gettime_ns((~pid << 3) | 2)
    _, status, usage = os.wait4(pid, 0)
    if status or not trace:
        raise RuntimeError(f"exit {os.waitstatus_to_exitcode(status)}, {len(trace)} samples")
    return dict(elapsed_ns=elapsed, cli_cpu_ns=cli_ns,
                total_cpu_us=round((usage.ru_utime + usage.ru_stime) * 1e6),
                cli_rss_kib=cli_peak, pool_rss_kib=pool_peak, trace=trace,
                samples=len(trace), last_gap_ns=elapsed - trace[-1][0])


if __name__ == "__main__":
    print(json.dumps(measure(sys.argv[1:])), file=sys.stderr)
