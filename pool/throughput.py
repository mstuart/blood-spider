#!/usr/bin/env python3
"""Compare fixed batches and refillable windows on the same loopback TLS origin."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import median
import sys
from time import perf_counter_ns, sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool.test import Fixture, ROBOTS, tls_server, worker


JOBS, WINDOW, PAGES = 4, 16, 64


class Origin(Fixture):
    def respond(self, site, path):
        if path != "/robots.txt":
            sleep(site.delays[int(path[1:])] / 1000)
        super().respond(site, path)


def measure(binary, site, width):
    site.clients.clear()
    paths = [f"/{i}" for i in range(PAGES)]
    urls = [site.url + path for path in paths]
    jobs = JOBS if width > JOBS else None
    start = perf_counter_ns()
    with worker(binary, CURL_CA_BUNDLE=site.ca) as run:
        rows = run(site.url + "/robots.txt", limit=ROBOTS)
        for pos in range(0, PAGES, width):
            rows.extend(run(*urls[pos:pos + width], jobs=jobs))
    elapsed = perf_counter_ns() - start

    expected = ["/robots.txt", *paths]
    if rows != [(200, b"", b"", b"", b"", path.encode()) for path in expected]:
        raise ValueError("response order or data changed")
    requests = [path for path, _, _ in site.clients]
    if requests[0] != expected[0] or sorted(requests) != sorted(expected):
        raise ValueError("missing or unexpected GET")
    peers = {peer for _, peer, _ in site.clients}
    if len(peers) != JOBS:
        raise ValueError(f"expected {JOBS} TLS connections, got {len(peers)}")
    return elapsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--baseline", type=Path, help="Older BSP1 helper")
    parser.add_argument("--rounds", type=int, default=9)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("expected at least one measured round")

    binary = args.binary.resolve(strict=True)
    cases = {"fixed": (binary, JOBS), "window": (binary, WINDOW)}
    if args.baseline:
        cases["baseline"] = (args.baseline.resolve(strict=True), JOBS)
    # Each workload has the same total requested sleep. Vary the placement
    # of slow pages for every round, including the discarded warmup.
    rng = Random(130)
    rounds = []
    with tls_server(Origin) as site:
        for trial in range(args.rounds + 1):
            mixed = [1, 1, 1, 21] * (PAGES // 4)
            rng.shuffle(mixed)
            workloads = {"uniform": [6] * PAGES, "mixed": mixed}
            order = [(work, case) for work in workloads for case in cases]
            rng.shuffle(order)
            samples = []
            for work, case in order:
                site.delays = workloads[work]
                program, width = cases[case]
                elapsed = measure(program, site, width)
                samples.append({"work": work, "case": case, "ns": elapsed})
            if trial:
                rounds.append({"delays_ms": workloads, "samples": samples})
    medians = {
        work: {case: median(sample["ns"] for row in rounds for sample in row["samples"]
                            if sample["case"] == case and sample["work"] == work) / 1e6
               for case in cases}
        for work in workloads
    }
    print(json.dumps({
        "jobs": JOBS, "window": WINDOW, "pages": PAGES, "median_ms": medians,
        "sha256": {case: sha256(program.read_bytes()).hexdigest() for case, (program, _) in cases.items()},
        "rounds": rounds,
    }))


if __name__ == "__main__":
    main()
