"""Linux memory sampler. The caller starts this monitor in a private session."""

import json
import os
import sys
from threading import Event, Thread
from time import perf_counter_ns as clock

INTERVAL_MS = 5
RESCAN_MS = 50


def members():
    # Linux may omit task/<tid>/children. All benchmark children inherit the
    # new session and no other process can join it from a different session.
    sid = os.getsid(0)
    if sid != os.getpid():
        raise RuntimeError("start the monitor in a new session")
    result = set()
    for name in os.listdir("/proc"):
        if name.isdigit():
            pid = int(name)
            try:
                if pid != sid and os.getsid(pid) == sid:
                    result.add(pid)
            except (ProcessLookupError, PermissionError):
                continue
    return result


def memory(pid):
    with open(f"/proc/{pid}/smaps_rollup", "rb") as file:
        fields = dict(line.split()[:2] for line in file if line.startswith((b"Pss:", b"Rss:")))
    return int(fields[b"Pss:"]), int(fields[b"Rss:"])


def sample(pid, start, stop, samples):
    next_scan = start + RESCAN_MS * 1_000_000 if "--https-pool" not in sys.argv else 0
    group = {pid}
    while not stop.is_set():
        if clock() >= next_scan:
            group = members()
            if len(group) > 1 or "--https-pool" not in sys.argv:
                next_scan = clock() + RESCAN_MS * 1_000_000
        if pid not in group:
            break
        try:
            pss, rss = memory(pid)
            children = [memory(child) for child in group if child != pid]
            samples.append(
                [
                    (clock() - start) // 1000,
                    pss,
                    sum(x for x, _ in children),
                    rss + sum(y for _, y in children),
                    len(group),
                ]
            )
        except (ProcessLookupError, FileNotFoundError, KeyError):
            next_scan = 0  # raced an exiting client
        stop.wait(INTERVAL_MS / 1000)


def main():
    samples, stop = [], Event()
    start = clock()
    # Spawn from this small monitor so the fixture's address space cannot
    # contaminate the client's resident high-water mark at fork.
    pid = os.posix_spawn(sys.argv[1], sys.argv[1:], os.environ)
    thread = Thread(target=sample, args=(pid, start, stop, samples))
    thread.start()
    _, status, usage = os.wait4(pid, 0)
    end = clock()
    stop.set()
    thread.join()
    if status:
        raise SystemExit(os.waitstatus_to_exitcode(status))
    print(
        json.dumps(
            {
                "elapsed_ns": end - start,
                "start_ns": start,
                "maxrss_kib": usage.ru_maxrss,
                "samples": [s for s in samples if s[0] * 1000 < end - start],
            }
        ),
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
