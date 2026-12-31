"""Check request refill, concurrency, robots and output order with both CLI transports."""
from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool.test import Fixture, Server, certificate, environment


class Pages(Fixture):
    def respond(self, site, path):
        status = 200
        if path == "/robots.txt":
            body = b"User-agent: *\nDisallow: /blocked\n"
        elif path == "/":
            body = b'<h1>0</h1><a href="/blocked">Blocked</a>' + b"".join(
                f'<a href="/{i}">{i}</a>'.encode() for i in range(1, site.size))
        else:
            with site.lock:
                site.active += 1
                site.peak = max(site.peak, site.active)
            if site.gate:
                if path == "/1":
                    site.first.set()
                    site.overlap = site.third.wait(3)
                elif path == "/2":
                    site.first.wait(3)
                elif path == "/3":
                    site.third.set()
            if site.backoff and path == "/1":
                status = 429
            elif site.backoff:
                time.sleep(.04)
            else:
                time.sleep(site.delays[int(path[1:]) - 1])
            body = f"<h1>{path[1:]}</h1>".encode()
            with site.lock:
                site.active -= 1
        self.send_response(status)
        if status == 429:
            self.send_header("Retry-After", "30")
        self.send_header("Content-Type", "text/plain" if path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def origin(secure):
    with tempfile.TemporaryDirectory() as tmp, Server(("127.0.0.1", 0), Pages) as site:
        if secure:
            tls = certificate(Path(tmp))
            site.socket = tls.wrap_socket(site.socket, server_side=True, do_handshake_on_connect=False)
        site.url = f"{'https' if secure else 'http'}://127.0.0.1:{site.server_port}"
        site.env = environment(CURL_CA_BUNDLE=str(Path(tmp) / "ca.pem"))
        site.lock = threading.Lock()
        site.first, site.third = threading.Event(), threading.Event()
        site.overlap = False
        thread = threading.Thread(target=site.serve_forever, daemon=True)
        thread.start()
        try:
            yield site
        finally:
            site.third.set()
            site.shutdown()
            thread.join()


def trial(site, binary, pool, delays, *, jobs=2, window=0, gate=False, backoff=False, extra=(), invalid=False):
    site.gate, site.backoff = gate, backoff
    site.clients, site.active, site.peak = [], 0, 0
    site.size = len(delays) + 1
    site.delays = delays
    command = [str(binary), "crawl", site.url + "/", "--depth", "1", "--limit", str(site.size),
               "--css", "h1", "--stream", "--delay-ms", "0", "--retries", "0", "--jobs", str(jobs)]
    if pool:
        command += ["--https-pool", str(pool)]
    if window:
        command += ["--window", str(window)]
    command.extend(extra)
    start = time.perf_counter_ns()
    run = subprocess.run(command, capture_output=True, timeout=60, env=site.env)
    elapsed = time.perf_counter_ns() - start
    paths = [path for path, *_ in site.clients]
    if invalid:
        assert run.returncode == 2 and not paths, (run, paths)
        return
    assert 0 < site.peak <= jobs, site.peak
    if backoff:
        assert run.returncode == 2 and f"/{window + 1}" not in paths, (run, paths)
        return
    assert run.returncode == 0, (run.stderr, paths)
    expected = ["/", *[f"/{i}" for i in range(1, site.size)]]
    assert Counter(paths) == Counter(["/robots.txt", *expected]), paths
    rows = [json.loads(line) for line in run.stdout.splitlines()]
    assert len(rows) == len(expected), rows
    for i, (row, path) in enumerate(zip(rows, expected)):
        assert row["source"] == site.url + path and row["key"] == "0", row
        assert row["ok"] is True and row["data"] == {"value": str(i)}, row
        assert len(row["checks"]) == 1, row
        check = row["checks"][0]
        assert check["name"] == "value" and check["value"] == str(i), row
        assert check["status"] == "ok" and check["confidence"] == 100, row
        assert check["detail"] == check["witness_value"] == "", row
    if gate:
        assert site.overlap, f"{site.url} did not fill the spare slot"
    return {"ns": elapsed, "verified": len(rows), "peak": site.peak, "requests": len(paths)}


if __name__ == "__main__":
    binary, helper = [Path(x).resolve(strict=True) for x in sys.argv[1:]]
    for secure in (False, True):
        with origin(secure) as site:
            pool = helper if secure else None
            delays = [0.002] * 21
            trial(site, binary, pool, delays, window=1, invalid=True)
            trial(site, binary, pool, delays, window=17, invalid=True)
            trial(site, binary, pool, delays, window=8, extra=("--auto-throttle",), invalid=True)
            if secure:
                trial(site, binary, None, delays, window=8, invalid=True)
            trial(site, binary, pool, delays, window=8, gate=True)
            trial(site, binary, pool, delays, jobs=3, window=16)
            trial(site, binary, pool, delays, window=8, backoff=True, extra=("--keep-going",))
    print("HTTP and HTTPS window refill, concurrency, order, robots and backoff checks passed")
