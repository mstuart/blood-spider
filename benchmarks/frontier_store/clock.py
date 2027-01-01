"""Measure one frontier work command from a small, fresh Linux parent."""

import os
import signal
import sys
from time import perf_counter_ns


def expired(*_):
    raise TimeoutError("frontier work exceeded its deadline")


def main(cmd):
    # A child can inherit a peak RSS floor at exec. Keep the TLS fixture and
    # earlier runs out of that floor, and record this launcher's own footprint.
    with open("/proc/self/status") as status:
        launcher = next(int(line.split()[1]) for line in status if line.startswith("VmRSS:"))
    signal.signal(signal.SIGALRM, expired)
    start = perf_counter_ns()
    pid = os.posix_spawn(cmd[0], cmd, os.environ, setpgroup=0)
    try:
        signal.alarm(120)
        _, status, usage = os.wait4(pid, 0)
        wall = perf_counter_ns() - start
    except TimeoutError:
        os.killpg(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
        raise
    finally:
        signal.alarm(0)
    if status:
        raise SystemExit(os.waitstatus_to_exitcode(status))
    # stdout belongs to Spider. Any diagnostic on stderr fails the sample.
    print(wall, round(usage.ru_utime * 1e6), round(usage.ru_stime * 1e6),
          usage.ru_maxrss, launcher, file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
