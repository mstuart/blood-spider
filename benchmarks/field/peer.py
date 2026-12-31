"""Compare Spider releases and aiohttp + lxml on an identical local crawl."""

import argparse
import json
import platform
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from statistics import median

import network

CLIENT = Path(__file__).with_name("peer_client.py").resolve()
PEER = "aiohttp-lxml"


class Arrivals(list):
    """Timestamp request arrivals under the fixture's existing lock."""

    def append(self, entry):
        now = time.perf_counter_ns()
        if not self:
            self.first = now
        self.last = now
        super().append(entry)


def trial(site, engine, builds, jobs, env, pool):
    with site.lock:
        site.clients = Arrivals()
        site.peak = 0
        site.pause = None
    if engine == PEER:
        command = [sys.executable, CLIENT, site.url, str(jobs)]
    else:
        command = [builds[engine], "crawl", site.url + "/", "--depth", "1", "--limit", str(len(site.pages)),
                   "--stream", "--css", "h1", "--jobs", str(jobs), "--delay-ms", "0", "--retries", "0"]
        if site.url.startswith("https:"):
            command.extend(["--https-pool", pool])
    peaks = {"spider_hwm_kib": 0, "combined_rss_kib": 0}
    stopped = threading.Event()
    start = time.perf_counter_ns()
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) as proc:
        monitor = threading.Thread(target=network.sample_memory,
                                   args=(proc.pid, stopped, peaks, "--https-pool" in command))
        monitor.start()
        try:
            raw, errors = proc.communicate(timeout=120)
            elapsed = time.perf_counter_ns() - start
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            stopped.set()
            monitor.join()
        if proc.returncode:
            raise RuntimeError(f"{engine} failed: {errors.decode(errors='replace')}")
    with site.lock:
        if not site.lock.wait_for(lambda: site.active == 0, timeout=5):
            raise RuntimeError("fixture did not drain")
        paths = [path for path, *_ in site.clients]
        connections = len({client for _, client, _ in site.clients})
        if not 1 <= site.peak <= jobs:
            raise RuntimeError("origin concurrency exceeded allowed range")
        if Counter(paths) != Counter([network.ROBOTS, *site.pages]) or paths[:2] != [network.ROBOTS, "/"]:
            raise RuntimeError("unexpected request set or initial sequence")
        span = site.clients.last - site.clients.first
    if engine != PEER:
        network.verify(site, raw, paths, [network.ROBOTS, *site.pages])
    rows = [json.loads(line) for line in raw.splitlines()]
    if any(row["ok"] is not True for row in rows):
        raise RuntimeError("row validation failed")
    actual = sorted((row["source"], row["data"]["value"]) for row in rows)
    expected = sorted((site.url + path, f"Title {i}") for i, path in enumerate(site.pages))
    if actual != expected:
        raise RuntimeError("wrong, missing, or duplicate titles or URLs")
    return {"engine": engine, "elapsed_ns": elapsed, "arrival_span_ns": span,
            "pages_per_second": round(len(rows) * 1e9 / elapsed, 2),
            "arrival_intervals_per_second": round((len(paths) - 1) * 1e9 / span, 2),
            "connections": connections, "requests": len(paths), "peak_origin_requests": site.peak,
            "main_hwm_kib": peaks["spider_hwm_kib"] or None, "combined_rss_kib": peaks["combined_rss_kib"] or None,
            "verified_rows": len(rows), "output_bytes": len(raw), "output_sha256": network.sha(raw),
            "normalized_sha256": network.sha(json.dumps(actual).encode())}


def measure(args, folder):
    tls = network.certificate(folder)
    env = network.environment(CURL_CA_BUNDLE=str(folder / "ca.pem"), SSL_CERT_FILE=str(folder / "ca.pem"))
    builds = {"old": args.old.resolve(strict=True), "current": args.current.resolve(strict=True)}
    pool = args.pool.resolve(strict=True)
    versions = {name: subprocess.check_output([exe, "--version"], text=True).strip() for name, exe in builds.items()}
    versions.update(python=platform.python_version(), aiohttp=version("aiohttp"), lxml=version("lxml"))
    pages = network.fixture(args.pages)
    report = {"platform": platform.platform(), "tls": ssl.OPENSSL_VERSION, "versions": versions,
              "sha256": {name: network.sha(file.read_bytes()) for name, file in
                         {**builds, "pool": pool, "peer_client": CLIENT}.items()},
              "pages": len(pages), "jobs": args.jobs, "rounds": args.rounds,
              "document_bytes": sum(map(len, pages.values())), "service_ms": network.SERVICE_MS,
              "sample_ms": network.SAMPLE_MS, "trials": [], "summary": {}}
    for scheme in ("http", "https"):
        with network.origin(scheme, tls) as site:
            site.pages = pages
            order = [*builds, PEER]
            samples = []
            for index in range(args.rounds):
                for engine in order:
                    sample = trial(site, engine, builds, args.jobs, env, pool)
                    samples.append({"round": index + 1, "scheme": scheme, **sample})
                order.append(order.pop(0))
            if len({row["output_sha256"] for row in samples if row["engine"] != PEER}) != 1:
                raise RuntimeError("Spider output differs between versions or trials")
            if len({row["normalized_sha256"] for row in samples}) != 1:
                raise RuntimeError("normalized output differs between engines or trials")
            report["trials"].extend(samples)
            for engine in order:
                rows = [r for r in samples if r["engine"] == engine]
                report["summary"][scheme + "-" + engine] = {
                    key: median(row[key] for row in rows) if all(row[key] is not None for row in rows) else None
                    for key in ("elapsed_ns", "arrival_span_ns", "pages_per_second", "arrival_intervals_per_second",
                                "requests", "connections", "peak_origin_requests", "main_hwm_kib", "combined_rss_kib")
                }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old", required=True, type=Path)
    parser.add_argument("--current", required=True, type=Path)
    parser.add_argument("--pool", type=Path, default=Path("./spider-pool"))
    parser.add_argument("--pages", type=int, default=1000)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--rounds", type=int, default=3)
    options = parser.parse_args()
    if not (2 <= options.pages <= 1000 and 1 <= options.jobs <= 16 and 1 <= options.rounds <= 20):
        parser.error("choose 2–1000 pages, 1–16 jobs, and 1–20 rounds")
    with tempfile.TemporaryDirectory() as directory:
        print(json.dumps(measure(options, Path(directory)), indent=2))
