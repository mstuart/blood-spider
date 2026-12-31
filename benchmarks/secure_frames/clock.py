"""Measure Spider and its one HTTPS helper on Linux, outside the fixture process."""

import json
import os
from pathlib import Path
import select
import sys
from time import clock_gettime_ns, perf_counter_ns

INTERVAL_MS = 5


def peak(path, parent):
    with (path / "status").open() as lines:
        for line in lines:
            if line.startswith("PPid:") and int(line.split()[1]) != parent:
                break
            if line.startswith("VmHWM:"):
                return int(line.split()[1])
    raise ProcessLookupError("process exited")


def measure(cmd):
    marker = Path(os.environ["SPIDER_MEASURE_PID"])
    marker.write_text("")
    start = perf_counter_ns()
    pid = os.posix_spawn(cmd[0], cmd, os.environ)
    # Waiting on a pidfd wakes immediately on exit, even between samples.
    wake = select.poll()
    fd = os.pidfd_open(pid)
    wake.register(fd, select.POLLIN)
    cli = Path("/proc") / str(pid)
    helper = None
    samples = cli_peak = pool_peak = 0
    last = start
    while not wake.poll(INTERVAL_MS):
        if helper is None:
            worker = marker.read_text().strip()
            if not worker.isdecimal():
                continue
            helper = cli.parent / worker
        try:
            a = peak(cli, os.getpid())
            b = peak(helper, pid)
        except (FileNotFoundError, ProcessLookupError):
            continue
        cli_peak, pool_peak = max(cli_peak, a), max(pool_peak, b)
        samples += 1
        last = perf_counter_ns()
    end = perf_counter_ns()
    os.close(fd)
    # Linux MAKE_PROCESS_CPUCLOCK(pid, CPUCLOCK_SCHED). Read the whole
    # thread group's CPU time after exit but before wait4 removes the PID.
    cli_ns = clock_gettime_ns((~pid << 3) | 2)
    _, status, usage = os.wait4(pid, 0)
    if status:
        raise RuntimeError(f"Spider exited with {os.waitstatus_to_exitcode(status)}")
    return dict(
        elapsed_ns=end - start,
        cli_cpu_ns=cli_ns,
        total_cpu_us=round((usage.ru_utime + usage.ru_stime) * 1e6),
        cli_rss_kib=cli_peak,
        pool_rss_kib=pool_peak,
        samples=samples,
        last_gap_ns=end - last,
    )


if __name__ == "__main__":
    print(json.dumps(measure(sys.argv[1:])), file=sys.stderr)
