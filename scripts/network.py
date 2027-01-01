#!/usr/bin/env python3
"""Exercise the compiled spider CLI over loopback. Usage: python3 network.py ./spider"""

import collections
import contextlib
import gzip
import zlib
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time


REDIRECTS = {
    "/loop": (302, "/loop"),
    "/cycle": (307, "/other-step"),
    "/other-step": (303, "/cycle#top"),
    "/tracked": (301, "/tracked?ref=card"),
    "/loop-alias": (308, "/cycle"),
    "/start-step": (302, "/step?n=0"),
    **{f"/step?n={i}": (status, f"?n={i + 1}")
       for i, status in enumerate((301, 302, 303, 307, 308))},
}


class Fixture(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        site = self.server
        path = self.path
        with site.lock:
            site.clients.append((path, self.client_address, self.headers.get("User-Agent")))
            site.visits[path] += 1
            count = site.visits[path]
            site.arrivals[path].append(time.monotonic())
            site.cookies[path].append(self.headers.get("Cookie", ""))
        status = 200
        headers = {}
        body = f"<title>{path}</title>"
        if path == "/robots.txt":
            body = site.robots
        elif path == "/seed":
            body = f"""<base href="/items/">
                <a href="a#one">A</a>
                <a href="./a#two">A again</a>
                <a href="b">B</a>
                <a href="/seed#top">seed</a>
                <a href="/blocked">blocked</a>
                <a href="{site.foreign}/offsite">another port</a>
                <a href="/ignored" rel="nofollow">ignored</a>
                <a href="mailto:ignored">mail</a>"""
        elif path in ("/items/a", "/items/b"):
            # Prove overlap at the server without races on client wall time.
            try:
                site.barrier.wait(timeout=5)
                site.overlap.set()
            except threading.BrokenBarrierError:
                pass
            body = '<a href="../leaf">leaf</a>'
        elif path in REDIRECTS:
            status, headers["Location"] = REDIRECTS[path]
        elif path == "/with-loop":
            body = '<a href="/loop-alias">Loop</a><a href="/leaf">Leaf</a>'
        elif path == "/cookie-step" and "step=done" not in self.headers.get("Cookie", ""):
            status = 303
            headers["Location"] = path
            headers["Set-Cookie"] = "step=done; Path=/"
        elif path in ("/jump", "/escape", "/forbidden"):
            status = 302
            headers["Location"] = {
                "/jump": "/leaf",
                "/escape": site.foreign + "/offsite",
                "/forbidden": "/blocked",
            }[path]
        elif path == "/store":
            body = '<a href="/book">Book</a>'
        elif path == "/book":
            filename = "original.html" if count == 1 else "changed.html"
            body = (Path(__file__).resolve().parents[1] / "examples" / filename).read_text()
        elif path == "/login":
            headers["Set-Cookie"] = "sample=local; HttpOnly; Path=/"
        elif path == "/me":
            body = "member" if "sample=local" in self.headers.get("Cookie", "") else "guest"
        elif path == "/busy" and count == 1:
            status = 429
            headers["Retry-After"] = "1"
        elif path == "/offline":
            status = 503
        elif path == "/over-budget":
            status = 429
            headers["Retry-After"] = "120"
        elif path == "/partial":
            status = 206
            body = "part"
            headers["Content-Range"] = "bytes 0-3/30"
        elif path == "/missing":
            status = 404
        elif path == "/slow":
            time.sleep(1)
        elif path == "/huge":
            body = "x" * (2 * 1024 * 1024 + 1)
        data = body.encode()
        if getattr(site, "coding", False):
            if "X-User-Config" in self.headers or self.headers.get("Accept-Encoding") != "gzip, deflate":
                self.send_error(406)
                return
            if path == "/robots.txt" and site.coding == "oversized":
                data = b" " * (512 * 1024 + 1)
            if site.coding == "raw":
                headers["Content-Encoding"] = "deflate"
                data = zlib.compress(data)[2:-4]
            elif path == "/deflate":
                headers["Content-Encoding"] = "deflate"
                data = zlib.compress(data)
            else:
                headers["Content-Encoding"] = "gzip"
                data = gzip.compress(data)
                if path == "/broken":
                    data = data[:-1]
        try:
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=UTF-8")
            self.send_header("Content-Length", str(len(data)))
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            # Expected when a transfer exceeds the size or timeout budget.
            pass


class KeepAlive(Fixture):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True


@contextlib.contextmanager
def server(handler=Fixture):
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as site:
        site.url = "http://127.0.0.1:" + str(site.server_port)
        site.foreign = "http://other.invalid"
        site.robots = "User-Agent: *\nDisallow: /blocked\n"
        site.lock = threading.Lock()
        site.visits = collections.Counter()
        site.clients = []
        site.arrivals = collections.defaultdict(list)
        site.cookies = collections.defaultdict(list)
        site.barrier = threading.Barrier(2)
        site.overlap = threading.Event()
        worker = threading.Thread(target=site.serve_forever, daemon=True)
        worker.start()
        try:
            yield site
        finally:
            site.shutdown()
            worker.join()


def main():
    binary = str(Path(sys.argv[1]).resolve(strict=True))
    # Run with an empty executable search path. The HTTP client must work
    # without curl, both when the server reuses sockets and when it closes.
    with tempfile.TemporaryDirectory() as empty:
        for handler, sockets in ((KeepAlive, 1), (Fixture, 3)):
            with server(handler) as site:
                result = subprocess.run(
                    [binary, "fetch", site.url + "/jump", "--delay-ms", "0", "--retries", "0"],
                    cwd=empty, env=dict(os.environ, HOME=empty, PATH=empty),
                    capture_output=True, text=True, timeout=8)
                assert result.returncode == 0 and result.stdout.strip() == "<title>/leaf</title>", result
                assert [path for path, _, _ in site.clients] == ["/robots.txt", "/jump", "/leaf"]
                assert len({peer for _, peer, _ in site.clients}) == sockets, site.clients
                assert all(agent.startswith("BloodSpider/") for _, _, agent in site.clients)

    with tempfile.TemporaryDirectory() as folder, server() as site, server() as other:
        site.foreign = other.url
        env = dict(os.environ, HOME=folder, NO_PROXY="*", no_proxy="*")

        def call(action, path, *options, error=None):
            command = [binary, action, site.url + path, "--delay-ms", "0", *options]
            run = subprocess.run(command, cwd=folder, env=env, timeout=15,
                                 capture_output=True, text=True)
            assert run.returncode == (2 if error else 0), (command, run.returncode, run.stderr)
            if error:
                assert error.lower() in run.stderr.lower(), (command, run.stderr)
                assert not run.stdout.strip(), (command, run.stdout[:200])
            return run.stdout.strip()

        Path(folder, ".curlrc").write_text('header = "X-User-Config: loaded"\n')
        env["CURL_HOME"] = folder
        # The native and cookie transports must both check the decoded policy.
        for options in ([], ["--cookies", "compression.jar"]):
            site.coding = True
            assert call("fetch", "/gzip", *options) == "<title>/gzip</title>"
            assert call("fetch", "/deflate", *options) == "<title>/deflate</title>"
            call("fetch", "/broken", *options, error="Content")
            call("fetch", "/blocked", *options, error="Robots")
            call("fetch", "/huge", *options, error="Limit")
            site.coding = "raw"
            assert call("fetch", "/raw", *options) == "<title>/raw</title>"
            call("fetch", "/blocked", *options, error="Robots")
            call("fetch", "/huge", *options, error="Limit")
            site.coding = "oversized"
            call("fetch", "/must-not-fetch", *options, error="Limit")
            assert site.visits["/must-not-fetch"] == 0
        site.coding = False

        # A partial run must save discovered links even at the page limit.
        flags = ["--depth", "2", "--state", "progress.json", "--jobs", "2"]
        first = json.loads(call("crawl", "/seed", *flags, "--limit", "1"))
        assert [p["url"] for p in first] == [site.url + "/seed"]
        assert site.visits["/items/a"] == 0
        resumed = call("crawl", "/seed", *flags, "--limit", "8", "--resume", "--format", "jsonl")
        pages = [json.loads(line) for line in resumed.splitlines()]
        assert site.overlap.is_set(), "two jobs did not overlap"
        assert [p["url"] for p in pages] == [
            site.url + path for path in ("/seed", "/items/a", "/items/b", "/leaf")
        ]
        assert [p["depth"] for p in pages] == [0, 1, 1, 2]
        assert all(p["status"] == 200 and p["html"] for p in pages)
        for path in ("/seed", "/items/a", "/items/b", "/leaf"):
            assert site.visits[path] == 1, site.visits
        assert site.visits["/ignored"] == 0
        before = site.visits.copy()
        assert json.loads(call("crawl", "/seed", *flags, "--resume")) == pages
        call("crawl", "/different", *flags, "--resume", error="State")
        call("crawl", "/seed", *flags, "--resume", "--cookies", "fresh.txt", error="State")
        original = Path(folder, "progress.json")
        damaged = json.loads(original.read_text())
        damaged["pages"].pop()
        original.write_text(json.dumps(damaged))
        call("crawl", "/seed", *flags, "--resume", error="State")
        assert site.visits == before

        # A listing has no product rows. Its child does. On a second visit
        # the site's old selector moves to the crossed-out comparison price.
        product = str(Path(__file__).resolve().parents[1] / "examples/product.json")
        rows = json.loads(call("crawl", "/store", "--schema", product))
        assert len(rows) == 1 and rows[0]["data"]["price"] == 29
        assert rows[0]["source"] == site.url + "/book"
        review = subprocess.run(
            [binary, "crawl", site.url + "/store", "--schema", product, "--delay-ms", "0"],
            capture_output=True, cwd=folder, timeout=10, env=env, text=True)
        assert review.returncode == 1 and not review.stderr, review
        [item] = json.loads(review.stdout)
        assert item["data"]["price"] is None and not item["ok"]
        assert item["checks"][-1]["status"] == "conflict"
        assert item["checks"][-1]["value"] == "49.00"
        assert item["checks"][-1]["witness_value"] == "29.00"

        assert call("fetch", "/jump") == "<title>/leaf</title>"
        call("fetch", "/forbidden", error="Robots")
        call("fetch", "/blocked", error="Robots")
        call("fetch", "/escape", error="Redirect")
        call("fetch", "/loop", error="Redirect")
        assert site.visits["/loop"] == 1
        call("fetch", "/cycle", error="Redirect")
        assert site.visits["/cycle"] == site.visits["/other-step"] == 1
        lines = call("crawl", "/with-loop", "--rolling", "--stream", "--window", "2", "--retries", "0")
        assert [json.loads(line)["url"] for line in lines.splitlines()] == [
            site.url + "/with-loop", site.url + "/leaf"]
        assert site.visits["/loop-alias"] == 1
        assert site.visits["/cycle"] == site.visits["/other-step"] == 2
        call("crawl", "/tracked", "--drop-query", "ref", error="Redirect")
        assert site.visits["/tracked"] == 1 and not site.visits["/tracked?ref=card"]
        assert call("fetch", "/step?n=0") == "<title>/step?n=5</title>"
        assert all(site.visits[f"/step?n={i}"] == 1 for i in range(6))
        call("fetch", "/start-step", error="Redirect")
        assert site.visits["/step?n=4"] == 2 and site.visits["/step?n=5"] == 1
        assert call("fetch", "/cookie-step", "--cookies", "step.jar") == "<title>/cookie-step</title>"
        assert site.visits["/cookie-step"] == 2
        assert site.visits["/blocked"] == 0
        assert not other.visits, other.visits

        call("fetch", "/login", "--cookies", "jar.txt")
        assert call("fetch", "/me", "--cookies", "jar.txt") == "member"
        assert call("fetch", "/me") == "guest"
        assert not any(site.cookies["/robots.txt"])
        if os.name == "posix":
            for name in ("jar.txt", "progress.json"):
                assert not (Path(folder, name).stat().st_mode & 0o077)

            jar = Path(folder, "jar.txt")
            alias = Path(folder, "link.txt")
            alias.symlink_to(jar)
            call("fetch", "/me", "--cookies", alias.name, error="Cookies")
            jar.chmod(0o644)
            call("fetch", "/me", "--cookies", jar.name, error="Cookies")
            assert site.visits["/me"] == 2

        assert call("fetch", "/busy", "--retries", "1") == "<title>/busy</title>"
        arrivals = site.arrivals["/busy"]
        assert len(arrivals) == 2 and arrivals[1] - arrivals[0] >= 0.95, arrivals
        call("fetch", "/offline", "--retries", "1", error="Status")
        assert site.visits["/offline"] == 2
        call("fetch", "/over-budget", "--retries", "1", error="Limit")
        assert site.visits["/over-budget"] == 1
        call("fetch", "/missing", "--retries", "1", error="Status")
        assert site.visits["/missing"] == 1
        call("fetch", "/partial", "--retries", "0", error="Status")
        call("fetch", "/slow", "--retries", "0", "--timeout-ms", "250", error="Timeout")
        call("fetch", "/huge", "--retries", "0", error="Limit")
    print("Passed loopback crawl, resume, scope, robots, concurrency, cookies and retry tests")


if __name__ == "__main__":
    main()
