"""Time one Spider process. A separate block samples both processes on Linux."""
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, sleep


def memory(pid):
    lines = (pid / "smaps_rollup").read_text().splitlines()[1:]
    values = {line.split()[0]: int(line.split()[1]) for line in lines}
    return values["Pss:"], values["Rss:"], values["Pss_Shmem:"]


def peaks(pid, marker):
    result = dict(samples=0, pss_kib=0, rss_sum_kib=0, shmem_kib=0, worker_kib=0, client_kib=0)
    client = Path("/proc") / str(pid)
    while True:
        # waitid observes exit without reaping the child. wait4 below owns
        # the sole reap so it can report CPU and process high-water RSS.
        if os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT | os.WNOHANG):
            break
        try:
            worker = marker.read_text().strip()
            if worker.isdecimal():
                target = client.parent / worker
                parent = (target / "stat").read_text().rsplit(")", 1)[1].split()[1]
                if parent == str(pid):
                    a, b, c = memory(client)
                    x, y, z = memory(target)
                    result["samples"] += 1
                    sample = dict(pss_kib=a+x, rss_sum_kib=b+y, shmem_kib=c+z, worker_kib=x, client_kib=a)
                    for key, value in sample.items():
                        result[key] = max(result[key], value)
        except (FileNotFoundError, ProcessLookupError, KeyError):
            # The helper exits near the end of the last sampling interval.
            pass
        sleep(0.001)
    return result


def main():
    marker = os.environ.get("SPIDER_MEASURE_PID")
    start = perf_counter_ns()
    pid = os.posix_spawn(sys.argv[1], sys.argv[1:], os.environ)
    try:
        extra = peaks(pid, Path(marker)) if marker else {}
    finally:
        _, status, usage = os.wait4(pid, 0)
    elapsed = perf_counter_ns() - start
    if status:
        raise SystemExit(os.waitstatus_to_exitcode(status))
    print(json.dumps(dict(ms=elapsed/1e6, start_ns=start,
                          cpu_ms=(usage.ru_utime + usage.ru_stime)*1000,
                          rss_kib=usage.ru_maxrss, faults=usage.ru_minflt, **extra)),
          file=sys.stderr)


if __name__ == "__main__":
    main()
