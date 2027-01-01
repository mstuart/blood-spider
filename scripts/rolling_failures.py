"""Compare fixed and rolling partial crawls on loopback and a synthetic HTTPS pipe."""

import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compact_frames import FRAME, ORIGIN, PAGE, ROBOTS, frame, request
from journal_window import run, urls
from window import Fixture, origin

CHILDREN = ["/first", "/drop", "/via", "/slow", "/missing", "/busy", "/last"]
INDEX = "".join(f'<a href="{path}">next</a>' for path in CHILDREN)
LAST = '<a href="/deep">next</a>'
FAILURES = [
    dict(index=2, depth=1, kind="transport", status=0),
    dict(index=3, depth=1, kind="http", status=503),
    dict(index=4, depth=1, kind="timeout", status=0),
    dict(index=5, depth=1, kind="http", status=404),
    dict(index=6, depth=1, kind="http", status=503),
]


class Mixed(Fixture):
    def respond(self, site, path):
        if path == "/first":
            site.overlap = site.last.wait(3)
        if path == "/drop":
            site.last.set()
            self.close_connection = True
            return
        status = {"/missing": 404, "/busy": 503, "/via": 302, "/target": 503}.get(path, 200)
        text = {"/robots.txt": "User-agent: *\nAllow: /\n", "/": INDEX, "/last": LAST}.get(path, path)
        self.send_response(status)
        if path == "/via":
            self.send_header("Location", "/target")
        self.send_header("Content-Type", "text/plain" if path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        if path == "/slow":
            self.wfile.write(b"x")
            site.first.wait(3)  # Time out while a body handle is open.
            self.close_connection = True
            return
        self.wfile.write(text.encode())


def command(binary, url, pool, stats, window):
    return [binary, "crawl", url + "/", "--stream", "--jobs", "2", "--window", str(window),
            "--depth", "2", "--delay-ms", "0", "--retries", "0", "--timeout-ms", "800",
            "--stats", stats, *(["--https-pool", pool] if pool else [])]


def expected(stats, attempted=9, pending=0):
    assert json.loads(stats.read_bytes()) == dict(
        attempted=attempted, succeeded=attempted - len(FAILURES), skipped=0,
        failed=len(FAILURES), pending=pending, failures=FAILURES), stats.read_text()


def check_origin(site, binary, pool, folder):
    stats = folder / "stats"
    cmd = command(binary, site.url, pool, stats, 4)
    fixed, paths = run(site, [*cmd, "--keep-going"], code=1)
    assert site.overlap and urls(site, fixed) == ["/", "/first", "/last", "/deep"], paths
    expected(stats)
    for schedule in (["--rolling"] if pool else ["--rolling", "--rolling-per-worker"]):
        site.last.clear()
        directory = folder / schedule
        live = [*cmd, schedule, "--keep-going"]
        rows, visits = run(site, live, code=1)
        assert rows == fixed and site.overlap and set(visits) == set(paths), visits
        expected(stats)

        # A segment write fails after the entire prefix of failures. The
        # previously published manifest must replay that exact prefix.
        journal = [*live, "--journal", directory]
        run(site, [*journal, "--limit", "1"])
        blocked = directory / "page-7.json"
        blocked.mkdir()
        stats.write_text("prior")
        resume = [*journal, "--resume"]
        prefix, _ = run(site, resume, code=2)
        assert stats.read_text() == "prior" and urls(site, prefix) == ["/", "/first"]
        blocked.rmdir()
        manifest = json.loads((directory / "manifest.json").read_bytes())
        assert manifest["cursor"] == manifest["attempts"] == 7
        assert not manifest["queue"][7]["attempted"]
        assert sorted(p.name for p in directory.glob("page-*")) == ["page-0.json", "page-1.json"]
        export = [binary, "export", directory, "--stats", stats]
        assert run(site, export, code=1) == (prefix, [])
        expected(stats, attempted=7, pending=1)
        assert run(site, [*cmd, schedule, "--journal", directory, "--resume"], code=2) == (b"", [])
        assert run(site, resume, code=1) == (fixed, ["/deep", "/last", "/robots.txt"])
        expected(stats)
        assert run(site, resume, code=1) == run(site, export, code=1) == (fixed, [])
        expected(stats)
        # A seed status is never a recoverable child failure.
        assert run(site, [*live[:2], site.url + "/busy", *live[3:]], code=2)[0] == b""


def helper(rolling, suffix):
    """Exercise per-URL errors before and after a redirect in one ordered batch."""
    output = sys.stdout.buffer

    def send(data):
        output.write(data)
        output.flush()

    request("BSP1", ["/robots.txt"], ROBOTS)
    send(frame("", b"text/plain"))
    request("BSP1", ["/"], PAGE)
    send(frame(INDEX))
    request("BSI1" if rolling else "BSW1", CHILDREN, PAGE, jobs=2)
    result = FRAME.pack
    body = (frame("first") + result(1, 0, 0, 0, 0, 0, 0) +
            result(0, 302, 0, 7, 0, 0, 0) + b"/target" +
            result(2, 0, 0, 0, 0, 0, 0) + result(0, 404, 0, 0, 0, 0, 0) +
            result(0, 503, 0, 0, 0, 0, 0))
    if suffix != "ok":
        send(body + {"malformed": result(1, 404, 0, 0, 0, 0, 0),
                     "fatal": result(4, 0, 0, 0, 0, 0, 0),
                     "trailing": result(2, 0, 0, 0, 0, 0, 0) + b"!",
                     "backoff": result(0, 503, 0, 0, 1, 0, 0) + b"1"}[suffix])
        return
    send(body + frame(LAST))
    request("BSP1", ["/target"], PAGE)
    send(result(0, 503, 0, 0, 0, 0, 0))
    request("BSP1", ["/deep"], PAGE)
    send(frame("deep"))


def check_pipe(binary, folder):
    pool, stats = folder / "worker", folder / "report"
    cmd = command(binary, ORIGIN, pool, stats, len(CHILDREN))
    for rolling in (False, True):
        for suffix in ("ok", "malformed", "fatal", "trailing", "backoff"):
            launch = [sys.executable, "-IB", str(Path(__file__).resolve()), "--helper", str(int(rolling)), suffix]
            pool.write_text("#!/bin/sh\nexec " + shlex.join(launch) + "\n")
            pool.chmod(0o700)
            stats.write_text("prior")
            args = [*cmd, "--keep-going", *(["--rolling"] if rolling else [])]
            proc = subprocess.run(args, capture_output=True, timeout=10)
            assert ORIGIN.encode() not in proc.stderr
            if suffix == "ok":
                assert proc.returncode == 1 and b"5 child requests failed out of 9 attempts" in proc.stderr, proc
                expected(stats)
                if rolling:
                    assert proc.stdout == fixed
                else:
                    fixed = proc.stdout
            else:
                assert proc.returncode == 2 and stats.read_text() == "prior", proc
                rows = [json.loads(line)["url"] for line in proc.stdout.splitlines()]
                assert rows == [ORIGIN + "/"] + ([ORIGIN + "/first"] if rolling else []), rows


if __name__ == "__main__":
    if sys.argv[1] == "--helper":
        helper(sys.argv[2] == "1", sys.argv[3])
    else:
        binary = Path(sys.argv[1]).resolve(strict=True)
        for pool in [None, *(Path(p).resolve(strict=True) for p in sys.argv[2:])]:
            with tempfile.TemporaryDirectory() as tmp, origin(bool(pool), Mixed) as site:
                try:
                    check_origin(site, binary, pool, Path(tmp))
                finally:
                    site.first.set()
        with tempfile.TemporaryDirectory() as tmp:
            check_pipe(binary, Path(tmp))
        print("Ordered child failures, journal recovery, redacted stats and fatal errors passed")
