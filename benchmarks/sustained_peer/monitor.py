"""Sample one client and its optional HTTPS helper in an isolated Linux session."""

import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns as clock, sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "refill_memory"))
import watch


def sample(pid, start, pooled):
    samples = []
    worker = None
    while not os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT | os.WNOHANG):
        try:
            if pooled and worker is None:
                others = watch.members() - {pid}
                if others:
                    worker, = others
            pss, client = watch.memory(pid)
            shared, helper = watch.memory(worker) if worker else (0, 0)
            samples.append([(clock() - start) // 1000, client, helper, pss + shared])
        except (ProcessLookupError, FileNotFoundError, KeyError):
            # One process can exit between the two reads.
            pass
        sleep(watch.INTERVAL_MS / 1000)
    return samples


if __name__ == "__main__":
    start = clock()
    child = os.posix_spawn(sys.argv[1], sys.argv[1:], os.environ)
    try:
        samples = sample(child, start, "--https-pool" in sys.argv)
    finally:
        _, status = os.waitpid(child, 0)
    if status:
        raise SystemExit(os.waitstatus_to_exitcode(status))
    print(json.dumps(dict(samples=samples, start_ns=start, ms=(clock() - start) / 1e6)), file=sys.stderr)
