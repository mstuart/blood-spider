"""Guard selector and local crawl medians against large performance losses."""
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

from crawl import CSS, Site, site_data
from run import HERE, REPO, build, fixture, run


def check(name, durations, reference, floor_ms):
    measured = statistics.median(durations) / 1e6
    # The checked-in run used a different host. Prefer broad limits over
    # rejecting small changes from timer jitter or VM scheduling.
    limit = max(3 * reference, floor_ms)
    line = f"{name}: {measured:.4f} ms (reference {reference:.4f} ms, limit {limit:.4f} ms)"
    print(line)
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a") as stream:
            print(f"- {line}", file=stream)
    if measured > limit:
        raise SystemExit("Performance limit exceeded. Reproduce on an idle host.")


def main(folder):
    worker = build(folder, blood_only=True)
    report = json.loads((HERE / "results.json").read_text())
    for sample in report["results"]:
        if sample["name"] != "Blood Spider" or sample["size"] != 1000:
            continue
        mode = sample["mode"]
        document, expected = fixture(1000, mode)
        path = folder / "catalog.html"
        path.write_bytes(document)
        times, _ = run(worker, path, mode, 36, expected)
        check("1000 " + mode, times[5:], sample["median_ms"], 1.5)

    report = json.loads((HERE / "crawl-results.json").read_text())
    with ThreadingHTTPServer(("127.0.0.1", 0), Site) as server:
        server.pages, expected = site_data()
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            cmd = [REPO / "spider", "crawl", f"http://127.0.0.1:{server.server_port}/",
                   "--css", CSS, "--format", "jsonl", "--jobs", "1", "--depth", "1",
                   "--delay-ms", "0", "--retries", "0"]
            times = []
            for _ in range(10):
                server.seen = []
                started = time.perf_counter_ns()
                raw = subprocess.check_output(cmd, timeout=10)
                times.append(time.perf_counter_ns() - started)
                rows = [json.loads(line) for line in raw.splitlines()]
                assert all(row["ok"] for row in rows)
                assert [row["data"]["value"] for row in rows] == expected
                assert server.seen == list(server.pages)
            check("26 HTTP requests", times[1:], report["median_ms"]["Blood Spider CLI"], 100)
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        main(Path(temp))
