#!/usr/bin/env python3
"""Exercise partial crawls and cookie jar safeguards over loopback."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from network import Fixture, server


class Origin(Fixture):
    def do_GET(self):
        site = self.server
        if self.path == "/robots.txt" and getattr(site, "offline", False):
            self.send_error(503)
            return
        if self.path == "/swap":
            site.jar.write_text("replaced while the request was in flight")
        if self.path not in ("/index", "/via", "/malformed", "/ambiguous", "/drop", "/partial-index",
                             "/partial-redirect", "/via-partial"):
            return super().do_GET()
        with site.lock:
            site.visits[self.path] += 1
        if self.path == "/drop":
            self.close_connection = True
            return
        self.send_response(302 if self.path in ("/via", "/via-partial", "/ambiguous") else 200)
        if self.path == "/via-partial":
            self.send_header("Location", "/partial")
        elif self.path == "/via":
            self.send_header("Location", "/slow")
        elif self.path == "/ambiguous":
            self.send_header("Location", "/one")
            self.send_header("Location", "/two")
        links = {
            "/index": ["a", "missing", "offline", "drop", "via", "b"],
            "/malformed": ["a", "ambiguous", "b"],
            "/partial-index": ["partial"],
            "/partial-redirect": ["via-partial"],
        }
        body = "".join(f'<a href="/{name}">{name}</a>' for name in links.get(self.path, [])).encode()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main(binary):
    exe = Path(binary).resolve(strict=True)
    with tempfile.TemporaryDirectory() as folder, server(Origin) as site:
        site.jar = Path(folder, "cookies.txt")

        def call(path, *args, code=2, retries=0, origin=site.url):
            cmd = [exe, "crawl", origin + path, "--jobs", "6", "--delay-ms", "0",
                   "--retries", str(retries), "--timeout-ms", "400", *args]
            run = subprocess.run(cmd, cwd=folder, capture_output=True, text=True, timeout=15,
                                 env=dict(os.environ, HOME=folder, NO_PROXY="*", no_proxy="*"))
            assert run.returncode == code, run
            assert origin not in run.stderr and folder not in run.stderr, run
            if code == 2:
                assert not run.stdout, run
                return run.stderr
            if "--stream" in args:
                return [json.loads(line) for line in run.stdout.splitlines()]
            return json.loads(run.stdout)

        # An unrelated private file must survive even if it resembles a jar.
        for content in ("Set-Cookie: private=data", "# Netscape HTTP Cookie File backup\n"):
            site.jar.write_text(content)
            site.jar.chmod(0o600)
            assert "Cookies" in call("/a", "--cookies", site.jar)
            assert site.jar.read_text() == content and not site.visits
        site.jar.write_text("")
        assert "Cookies" in call("/swap", "--cookies", site.jar)
        assert site.jar.read_text() == "replaced while the request was in flight"
        site.jar.write_text("")

        site.offline = True
        assert "Status" in call("/a", "--keep-going")
        assert not site.visits["/a"]
        site.offline = False
        assert "Status" in call("/offline", "--keep-going")
        assert "Status" in call("/partial-index", "--keep-going")
        assert "Status" in call("/partial-redirect", "--keep-going")
        assert "Transport" in call("/malformed", "--keep-going")
        assert "Transport" in call("/drop")
        call("/index")
        assert not site.visits["/slow"]

        for extra in (["--state", "progress.json"], ["--stream", "--cookies", site.jar]):
            site.visits.clear()
            stats = Path(folder, "stream.json" if "--stream" in extra else "batch.json")
            pages = call("/index", "--keep-going", "--stats", stats, *extra, code=1, retries=1)
            assert [page["url"] for page in pages] == [site.url + path for path in ("/index", "/a", "/b")]
            assert site.visits == {"/robots.txt": 1, "/index": 1, "/a": 1, "/missing": 1, "/offline": 2,
                                   "/drop": 2, "/via": 1, "/slow": 2, "/b": 1}, site.visits
            data = json.loads(stats.read_text())
            assert (data["attempted"], data["succeeded"], data["failed"]) == (7, 3, 4), data
            assert data["skipped"] == data["pending"] == 0, data
            assert data["failures"] == [
                dict(index=2, depth=1, kind="http", status=404),
                dict(index=3, depth=1, kind="http", status=503),
                dict(index=4, depth=1, kind="transport", status=0),
                dict(index=5, depth=1, kind="timeout", status=0),
            ], data
            assert site.url not in stats.read_text()
            if "--state" in extra:
                before = site.visits.copy()
                replay = Path(folder, "replay.json")
                assert call("/index", "--keep-going", "--resume", "--stats", replay, *extra, code=1) == pages
                assert json.loads(replay.read_text())["failures"] == data["failures"]
                assert "State" in call("/index", "--resume", *extra)
                assert site.visits == before

        # Inject valid transient failures and then a malformed frame into
        # the child wave. Only validated per-URL failures may be skipped.
        if os.name == "posix":
            worker = Path(folder, "worker")
            worker.write_text(f"#!{sys.executable}\n" + WORKER)
            worker.chmod(0o700)
            flags = ["--keep-going", "--https-pool", worker]
            pages = call("/mixed", *flags, code=1, origin="https://example.invalid")
            assert [p["html"] for p in pages[1:]] == ["a", "b"]
            assert "Transport" in call("/bad", *flags, origin="https://example.invalid")
    print("Passed ordered partial crawl, retry, timeout, protocol and cookie jar checks")


WORKER = """
import struct
import sys

for line in sys.stdin:
    _, count, *_ = line.split()
    for _ in range(int(count)):
        name = sys.stdin.readline().strip().rsplit("/", 1)[-1]
        body = name.encode()
        code, status = 0, 200
        if name == "robots.txt":
            body = b""
        elif name in ("mixed", "bad"):
            last = "timeout" if name == "mixed" else "malformed"
            body = f"<a href=/a>A</a><a href=/down>D</a><a href=/{last}>X</a><a href=/b>B</a>".encode()
        elif name in ("down", "timeout", "malformed"):
            code, status, body = (1 if name == "down" else 2), (200 if name == "malformed" else 0), b""
        sys.stdout.buffer.write(struct.pack("<7I", code, status, 0, 0, 0, 0, len(body)) + body)
    sys.stdout.buffer.flush()
"""


if __name__ == "__main__":
    main(sys.argv[1])
