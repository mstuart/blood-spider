"""Exercise a shared disk queue under four native workers on four loopback origins."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from network import ROBOTS, fixture, origin, sha


def measure(binary, count, ttl=0):
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        folder = Path(tmp) / "queue"
        sites = [stack.enter_context(origin("http", None)) for _ in range(4)]
        expected = {}
        for site in sites:
            site.pages = fixture(count)
            site.clients = []
            site.peak, site.pause = 0, None
            for index, path in enumerate(site.pages):
                expected[site.url + path] = [f"Title {index}"]

        def call(action, *options, data=""):
            return subprocess.run(
                [binary, "frontier", action, folder, *options],
                env={**os.environ, "NO_PROXY": "*", "no_proxy": "*"},
                capture_output=True, input=data, check=True, text=True, timeout=180,
            ).stdout

        seeds = "".join(site.url + "/\n" + site.url + "/#repeat\n" for site in sites)
        assert json.loads(call("enqueue", "--depth", "1", data=seeds)) == {"submitted": 8}

        def worker():
            options = ["--robots-ttl-ms", str(ttl)] if ttl else []
            return json.loads(call("work", *options, "--adaptive", "--jobs", "4", "--css", "h1",
                                   "--limit", str(count * 4), "--delay-ms", "0", "--retries", "0"))

        start = time.perf_counter_ns()
        snapshots = 0
        with ThreadPoolExecutor(max_workers=4) as pool:
            running = [pool.submit(worker) for _ in sites]
            while not all(task.done() for task in running):
                snapshot = json.loads(call("status"))
                assert 0 <= snapshot["leased"] <= min(16, snapshot["pending"])
                assert not snapshot["failed"]
                snapshots += 1
                time.sleep(.05)
            workers = [task.result() for task in running]
        elapsed = time.perf_counter_ns() - start
        assert sum(row["processed"] for row in workers) == len(expected)
        assert not any(row["failed"] for row in workers)
        assert json.loads(call("status")) == dict(pending=0, succeeded=len(expected), leased=0, failed=0)
        rows = [json.loads(line) for line in call("export").splitlines()]
        assert len(rows) == len(expected)
        assert {row["url"]: row["values"] for row in rows} == expected
        stats = []
        for site in sites:
            counts = Counter(path for path, *_ in site.clients)
            policies = counts.pop(ROBOTS)
            assert counts == Counter(site.pages.keys())
            assert 1 <= site.peak <= 4 and policies > 0
            stats.append(dict(peak=site.peak, pages=len(counts), policies=policies))
        return dict(binary=sha(binary.read_bytes()), robots_ttl_ms=ttl, workers=workers, origins=stats, snapshots=snapshots,
                    verified=len(rows), work_ns=elapsed, pages_per_second=round(len(rows) * 1e9 / elapsed, 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spider", type=Path, required=True)
    parser.add_argument("--per-origin", type=int, default=250)
    parser.add_argument("--robots-ttl-ms", type=int, default=0)
    args = parser.parse_args()
    if not 0 <= args.robots_ttl_ms <= 3600000:
        parser.error("robots policy lifetime must be between 0 and 3600000 ms")
    if not 2 <= args.per_origin <= 1000:
        parser.error("choose between 2 and 1000 pages per origin")
    print(json.dumps(measure(args.spider.resolve(strict=True), args.per_origin, args.robots_ttl_ms), indent=2))
