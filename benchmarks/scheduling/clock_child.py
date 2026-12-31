"""Time one Linux process and optionally run the historical memory sampler."""

import json
import os
import signal
import sys
from hashlib import sha256
from pathlib import Path
from threading import Event, Thread
from time import perf_counter_ns as clock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "refill_memory"))
import watch

LIMIT = 4 * 1024**2


def expired(*_args):
    raise TimeoutError("client exceeded deadline")


def capture(pipe, start):
    digest = sha256()
    seen = lines = 0
    first = []
    while block := pipe.read(65536):
        now = clock() - start
        seen += len(block)
        if seen > LIMIT:
            raise ValueError("excessive output")
        digest.update(block)
        lines += block.count(b"\n")
        while len(first) < min(lines, 2):
            first.append(now)
    if len(first) < 2:
        raise ValueError("missing index or first child")
    return {
        "output_sha256": digest.hexdigest(),
        "rows": lines,
        "index_ns": first[0],
        "child_ns": first[1],
    }


def measure(cmd, monitored, deadline=20):
    samples, stop, errors = [], Event(), []

    def monitor():
        try:
            watch.sample(pid, start, stop, samples)
        except Exception as exc:  # noqa: BLE001 - relay sampler failures to the caller
            errors.append(exc)

    thread = Thread(target=monitor, daemon=True) if monitored else None
    rd, wr = os.pipe()
    with os.fdopen(rd, "rb", buffering=0) as pipe:
        try:
            start = clock()
            pid = os.posix_spawn(
                cmd[0], cmd, os.environ, file_actions=[(os.POSIX_SPAWN_DUP2, wr, 1)]
            )
        finally:
            os.close(wr)
        reaped = False
        try:
            signal.alarm(deadline)
            if thread:
                thread.start()
            stats = capture(pipe, start)
            _, status, usage = os.wait4(pid, 0)
            elapsed = clock() - start
            reaped = True
        finally:
            signal.alarm(0)
            stop.set()
            if not reaped:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(pid, 0)
            if thread and thread.ident is not None:
                thread.join(timeout=2)
                if thread.is_alive():
                    raise TimeoutError("monitor did not stop")
    if errors:
        raise errors[0]
    if status:
        raise RuntimeError(f"client exit {os.waitstatus_to_exitcode(status)}")
    return dict(
        stats,
        start_ns=start,
        elapsed_ns=elapsed,
        cpu_us=round((usage.ru_utime + usage.ru_stime) * 1e6),
        voluntary=usage.ru_nvcsw,
        involuntary=usage.ru_nivcsw,
        rss_kib=usage.ru_maxrss,
        samples=[row for row in samples if row[0] * 1000 < elapsed],
    )


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, expired)
    print(json.dumps(measure(sys.argv[2:], sys.argv[1] == "monitored")))
