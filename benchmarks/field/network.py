"""Compare two Spider builds on controlled HTTP and HTTPS crawls and journal resume."""

import argparse
import hashlib
import json
import os
import platform
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pool.test import Fixture, Server, certificate, environment

ROBOTS = "/robots.txt"
SERVICE_MS = 2
SAMPLE_MS = 5


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fixture(count):
    # A duplicate link and a disallowed URL must generate no extra requests.
    links = "".join(f'<a href="/p/{i}">item</a>' for i in range(1, count))
    links += '<a href="/p/1#again">again</a><a href="/private">private</a>'
    pages = {"/": f"<h1>Title 0</h1>{links}".encode()}
    for i in range(1, count):
        pages[f"/p/{i}"] = (f"<h1>Title {i}</h1><p>" + "data " * 1600 + "</p>").encode()
    return pages


class Handler(Fixture):
    def respond(self, site, path):
        with site.lock:
            site.active += 1
            site.peak = max(site.peak, site.active)
        try:
            if path == site.pause:
                site.paused.set()
                if not site.release.wait(30):
                    raise TimeoutError("interruption missing")
            if path == ROBOTS:
                body = b"User-agent: *\nDisallow: /private\n"
            elif path in site.pages:
                body = site.pages[path]
                time.sleep(SERVICE_MS / 1000)
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain" if path == ROBOTS else "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        finally:
            with site.lock:
                site.active -= 1
                site.lock.notify_all()


@contextmanager
def origin(scheme, tls):
    with Server(("127.0.0.1", 0), Handler) as site:
        if scheme == "https":
            site.socket = tls.wrap_socket(site.socket, server_side=True, do_handshake_on_connect=False)
        site.url = f"{scheme}://127.0.0.1:{site.server_port}"
        site.lock = threading.Condition()
        site.active = 0
        worker = threading.Thread(target=site.serve_forever, daemon=True)
        worker.start()
        try:
            yield site
        finally:
            site.shutdown()
            worker.join()


def helper_path(pid):
    # Some Linux builds omit /proc/<pid>/task/<pid>/children. Locate the
    # directly spawned HTTPS process by parent id, newest processes first.
    for n in sorted((int(k) for k in os.listdir("/proc") if k.isdigit()), reverse=True):
        if n <= pid:
            break
        path = Path("/proc") / str(n)
        try:
            if (path / "stat").read_text().rsplit(")", 1)[1].split()[1] == str(pid):
                return path
        except OSError:
            continue
    return None


def sample_memory(pid, stopped, peaks, tls):
    """Sample Linux process memory. Keep the parent's high-water mark separate."""
    main = Path(f"/proc/{pid}")
    helper = None
    while not stopped.is_set() and main.exists():
        try:
            if tls and helper is None:
                helper = helper_path(pid)
            rss = 0
            for proc in ([main, helper] if helper else [main]):
                for line in (proc / "status").read_text().splitlines():
                    if line.startswith("VmRSS:"):
                        rss += int(line.split()[1])
                    if proc == main and line.startswith("VmHWM:"):
                        peaks["spider_hwm_kib"] = max(peaks["spider_hwm_kib"], int(line.split()[1]))
            if not tls or helper:
                peaks["combined_rss_kib"] = max(peaks["combined_rss_kib"], rss)
        except OSError:
            pass  # A short-lived process may have just exited.
        stopped.wait(SAMPLE_MS / 1000)


def run(site, binary, pool, env, jobs, *, journal=None, pause=None, resume=False):
    with site.lock:
        site.clients, site.peak, site.pause = [], 0, pause
        site.paused, site.release = threading.Event(), threading.Event()
    command = [binary, "crawl", site.url + "/", "--depth", "1", "--limit", str(len(site.pages)),
               "--stream", "--css", "h1", "--jobs", str(jobs), "--delay-ms", "0", "--retries", "0"]
    if site.url.startswith("https:"):
        command.extend(["--https-pool", pool])
    if journal:
        command.extend(["--journal", journal])
    if resume:
        command.append("--resume")
    peaks = {"spider_hwm_kib": 0, "combined_rss_kib": 0}
    stopped = threading.Event()
    start = time.perf_counter_ns()
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                          start_new_session=True) as proc:
        monitor = threading.Thread(target=sample_memory, args=(proc.pid, stopped, peaks, "--https-pool" in command))
        monitor.start()
        try:
            if pause:
                if not site.paused.wait(15):
                    raise TimeoutError("journal did not reach the interruption point")
                # Interrupt the isolated test group while the fixture holds the response.
                os.killpg(proc.pid, signal.SIGKILL)
            raw, errors = proc.communicate(timeout=120)
            elapsed = time.perf_counter_ns() - start
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            stopped.set()
            site.release.set()
            monitor.join()
        if proc.returncode != (-signal.SIGKILL if pause else 0):
            raise RuntimeError(f"{binary.name} failed: {errors.decode(errors='replace')}")
    with site.lock:
        if not site.lock.wait_for(lambda: site.active == 0, timeout=5):
            raise RuntimeError("fixture did not drain")
        paths = [path for path, *_ in site.clients]
        connections = len({client for _, client, _ in site.clients})
        if site.peak > jobs:
            raise RuntimeError("origin concurrency exceeded the job limit")
    metrics = {"elapsed_ns": elapsed, "requests": len(paths), "connections": connections,
               "peak_origin_requests": site.peak, "output_sha256": sha(raw), "output_bytes": len(raw),
               **{key: value or None for key, value in peaks.items()}}
    return raw, paths, metrics


def verify(site, raw, paths, expected_requests):
    if Counter(paths) != Counter(expected_requests):
        raise RuntimeError(f"request mismatch: {Counter(paths) - Counter(expected_requests)} extra, "
                           f"{Counter(expected_requests) - Counter(paths)} missing")
    rows = [json.loads(line) for line in raw.splitlines()]
    actual = [(row["source"], row["data"]["value"], row["ok"]) for row in rows]
    expected = [(site.url + path, f"Title {i}", True) for i, path in enumerate(site.pages)]
    if actual != expected:
        raise RuntimeError(f"row content or order mismatch ({len(rows)} rows)")


def recovery(site, binary, pool, env, journal):
    site.pages = fixture(33)
    paths = list(site.pages)
    partial, before, _ = run(site, binary, pool, env, 1, journal=journal, pause=paths[16])
    if before != [ROBOTS, *paths[:17]] or len(partial.splitlines()) != 16:
        raise RuntimeError("unexpected prefix before interruption")
    resumed, after, metrics = run(site, binary, pool, env, 1, journal=journal, resume=True)
    verify(site, resumed, after, [ROBOTS, *paths[16:]])
    replay, offline, _ = run(site, binary, pool, env, 1, journal=journal, resume=True)
    if not resumed.startswith(partial) or replay != resumed or offline:
        raise RuntimeError("recovery or completed replay mismatch")
    return {"committed": 16, "resumed_rows": len(paths), "interrupted_requests": len(before),
            "refetched_committed": 0, "replay_requests": len(offline), "resume": metrics}


def measure(args, folder):
    tls = certificate(folder)
    env = environment(CURL_CA_BUNDLE=str(folder / "ca.pem"), SSL_CERT_FILE=str(folder / "ca.pem"))
    builds = {"old": args.old.resolve(strict=True), "current": args.current.resolve(strict=True)}
    pool = args.pool.resolve(strict=True)
    versions = {name: subprocess.check_output([exe, "--version"], text=True).strip() for name, exe in builds.items()}
    pages = fixture(args.pages)
    report = {"platform": platform.platform(), "tls": ssl.OPENSSL_VERSION, "versions": versions,
              "binary_sha256": {name: sha(exe.read_bytes()) for name, exe in {**builds, "pool": pool}.items()},
              "pages": len(pages), "document_bytes": sum(map(len, pages.values())), "jobs": args.jobs,
              "rounds": args.rounds, "service_ms": SERVICE_MS, "sample_ms": SAMPLE_MS,
              "trials": [], "recovery": {}, "summary": {}}
    for scheme in ("http", "https"):
        with origin(scheme, tls) as site:
            site.pages = pages
            expected = None
            for index in range(args.rounds):
                order = list(builds) if index % 2 == 0 else list(reversed(builds))
                for build in order:
                    raw, paths, metrics = run(site, builds[build], pool, env, args.jobs)
                    verify(site, raw, paths, [ROBOTS, *pages])
                    if expected is None:
                        expected = raw
                    if raw != expected:
                        raise RuntimeError(f"{scheme} stdout changed across builds or runs")
                    metrics["pages_per_second"] = round(len(pages) * 1e9 / metrics["elapsed_ns"], 2)
                    report["trials"].append({"round": index + 1, "scheme": scheme, "build": build, **metrics})
            report["recovery"][scheme] = {
                name: recovery(site, exe, pool, env, folder / (name + "-" + scheme)) for name, exe in builds.items()
            }
            if len({item["resume"]["output_sha256"] for item in report["recovery"][scheme].values()}) != 1:
                raise RuntimeError("resumed output differs across builds")
            for build in builds:
                rows = [row for row in report["trials"] if row["scheme"] == scheme and row["build"] == build]
                report["summary"][scheme + "-" + build] = {
                    key: median(row[key] for row in rows) if all(row[key] is not None for row in rows) else None
                    for key in ("elapsed_ns", "pages_per_second", "requests", "connections", "peak_origin_requests",
                                "spider_hwm_kib", "combined_rss_kib")
                }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old", required=True, type=Path)
    parser.add_argument("--current", required=True, type=Path)
    parser.add_argument("--pool", type=Path, default=Path("./spider-pool"))
    parser.add_argument("--pages", type=int, default=512)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--rounds", type=int, default=3)
    options = parser.parse_args()
    if not (2 <= options.pages <= 1000 and 1 <= options.jobs <= 16 and 1 <= options.rounds <= 20):
        parser.error("choose 2–1000 pages, 1–16 jobs, and 1–20 rounds")
    with tempfile.TemporaryDirectory() as directory:
        print(json.dumps(measure(options, Path(directory)), indent=2))
