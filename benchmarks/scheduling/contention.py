"""Profile Linux client CPU and waits on synthetic HTTP/1.1 loopback replies.

python3 -I -B benchmarks/scheduling/contention.py ./spider [--control ./prior] [--trace]

Compare rolling to fixed on one build, or two rolling builds with --control.
Only the timed client's resource counters enter the medians. An optional
separate strace run counts syscalls. Its timings are deliberately discarded.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import resource
import shutil
from statistics import median
import subprocess
import sys
from time import monotonic_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
from schedule import Arrivals, command, documents, network, origin, reference, require
from measure import quota


def trial(site, binary, mode, jobs, expected, trace=False):
    site.clients = Arrivals()
    cmd = command(site, mode, {"spider": binary})
    cmd[cmd.index("--jobs") + 1] = str(jobs)
    if trace:
        tracer = shutil.which("strace")
        require(tracer is not None, "--trace needs strace")
        cmd = [tracer, "-f", "-qq", "-c", *cmd]
    env = network.environment()
    before = quota()
    start = resource.getrusage(resource.RUSAGE_CHILDREN)
    clock = monotonic_ns()
    process = subprocess.run(cmd, env=env, capture_output=True, timeout=20)
    wall = monotonic_ns() - clock
    end = resource.getrusage(resource.RUSAGE_CHILDREN)
    hits = None if before is None else quota() - before
    require(process.returncode == 0, f"client failed {process.stderr[:300]!r}")
    require(sha256(process.stdout).hexdigest() == expected, "incorrect ordered rows")
    visits = [path for path, _, _ in site.clients]
    require(visits[:2] == [network.ROBOTS, "/"] and
            Counter(visits) == Counter([network.ROBOTS, *site.pages]), "request coverage")
    require(len({peer for _, peer, _ in site.clients}) == jobs, "connection count")
    if trace:
        counts = {}
        for line in process.stderr.decode().splitlines():
            fields = line.split()
            if len(fields) >= 5 and fields[3].isdigit() and fields[-1] != "total":
                counts[fields[-1]] = int(fields[3])
        require(counts.get("sendto", 0) >= len(visits), "check strace output format")
        return counts
    user = round((end.ru_utime - start.ru_utime) * 1e6)
    system = round((end.ru_stime - start.ru_stime) * 1e6)
    return dict(wall_us=wall // 1000, cpu_us=user + system, user_us=user, system_us=system,
                voluntary=end.ru_nvcsw - start.ru_nvcsw,
                involuntary=end.ru_nivcsw - start.ru_nivcsw, quota_events=hits)


def measure(cases, jobs, rounds, size, trace):
    pages = documents(*size)
    pairs = []
    with origin("http", None, pages) as site:
        expected = reference.expected(site.url, len(pages))[0]
        for index in range(rounds):
            order = list(cases)[::(-1 if index % 2 else 1)]
            pairs.append({key: trial(site, *cases[key], jobs, expected) for key in order})
    medians = {
        key: {field: median(pair[key][field] for pair in pairs)
              for field in pairs[0][key] if field != "quota_events"}
        for key in cases
    }
    ratios = {field: median(pair["rolling"][field] / pair["control"][field] for pair in pairs)
              for field in ("cpu_us", "wall_us")}
    clean = sum(all(row["quota_events"] == 0 for row in pair.values()) for pair in pairs)
    result = dict(jobs=jobs, children=len(pages)-1, added_bytes=size[1], medians=medians,
                  paired_ratio=ratios, pairs_without_quota_events=clean, pairs=pairs)
    if trace and jobs == 4:
        sample = documents(17 if size[1] else 49, size[1])
        with origin("http", None, sample) as site:
            expected = reference.expected(site.url, len(sample))[0]
            result["trace_children"] = len(sample) - 1
            result["syscalls"] = {key: trial(site, *case, jobs, expected, True)
                                  for key, case in cases.items()}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--control", type=Path, help="Compare against another rolling build")
    parser.add_argument("--rounds", type=int, default=4, choices=(2, 4, 6, 8, 12))
    parser.add_argument("--trace", action="store_true", help="Count calls in smaller, untimed runs")
    args = parser.parse_args()
    new = args.binary.resolve(strict=True)
    control = (args.control.resolve(strict=True), "rolling") if args.control else (new, "window16")
    cases = {"control": control, "rolling": (new, "rolling")}
    runs = [measure(cases, jobs, args.rounds, size, args.trace)
            for size in [(321, 0), (49, 248000)] for jobs in [1, 4]]
    binaries = {name: dict(mode=mode, sha256=sha256(path.read_bytes()).hexdigest())
                for name, (path, mode) in cases.items()}
    print(json.dumps(dict(binaries=binaries, runs=runs), indent=2))
