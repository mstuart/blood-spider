#!/usr/bin/env python3
"""Exercise conditional GET, private cache handling and offline extraction on loopback."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading


DATE = "Wed, 21 Oct 2015 07:28:00 GMT"
TAG = 'W/"private-tag"'
FIRST = "<h1>Private story</h1>"
NEXT = "<h1>Private story 2</h1>"
SCRIPT = NEXT + "<script>var counter = 1</script>"
PATH = "/latest?key=private-query"


class Service(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        host = self.server
        host.requests.append((self.path, self.headers.get("If-None-Match"),
                              self.headers.get("If-Modified-Since")))
        if self.path == "/robots.txt" and host.paused:
            host.entered.set()
            host.resume.wait(timeout=5)
        if self.path == "/robots.txt":
            code, body, headers = 200, "User-agent: *\nDisallow: /private", []
        elif self.path == PATH and host.redirect:
            code, body, headers = 302, "", [("Location", host.redirect)]
        else:
            code, body, headers = host.reply
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Set-Cookie", "private-cookie=1")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass


def exercise(server, work):
    server.requests = []
    server.paused = False
    server.redirect = ""
    origin = f"http://127.0.0.1:{server.server_port}"
    cache = work / "private-state"
    output = work / "private-output"
    env = dict(os.environ, NO_PROXY="*", no_proxy="*")

    def run(path=PATH, store=cache, out=output, error=False, extra=()):
        command = [sys.argv[1], "refresh", origin + path, "--delay-ms", "0", "--retries", "0"]
        if store:
            command.extend(["--cache", store])
        if out:
            command.extend(["--output", out])
        proc = subprocess.run(command + list(extra), capture_output=True, timeout=8, env=env)
        for secret in (origin, "private-", "Private story", DATE):
            assert secret.encode() not in proc.stderr + proc.stdout, proc
        if error:
            assert proc.returncode == 2 and proc.stderr and not proc.stdout, proc
        else:
            assert proc.returncode == 0 and not proc.stderr, proc
            return json.loads(proc.stdout)

    def page(status, body, headers, sent, reason, changed, markdown, expected):
        server.reply = status, body, headers
        start = len(server.requests)
        report = run()
        assert server.requests[start:] == [("/robots.txt", None, None), (PATH, *sent)]
        assert report == dict(status=status, conditional=any(sent), reason=reason,
                              changed=changed, markdown_changed=markdown,
                              bytes=len(expected.encode())), report
        assert output.read_text() == expected

    # A 304 without a corresponding conditional request is never a cache hit.
    server.reply = 304, "", []
    run(error=True)
    assert not cache.exists() and not output.exists()
    both = [("Etag", TAG), ("Last-Modified", DATE)]
    page(200, FIRST, both, (None, None), "initial", True, True, FIRST)
    assert b"private-query" not in cache.read_bytes() and b"private-cookie" not in cache.read_bytes()
    if os.name == "posix":
        for file in (output, cache):
            assert file.stat().st_mode & 0o777 == 0o600
    output.unlink()
    page(304, "", [], (TAG, DATE), "not_modified", False, False, FIRST)
    page(200, FIRST, [("Last-Modified", DATE)], (TAG, DATE), "identical", False, False, FIRST)
    page(304, "", [], (None, DATE), "not_modified", False, False, FIRST)
    page(200, NEXT, [], (None, DATE), "content", True, True, NEXT)
    page(200, NEXT, [], (None, None), "identical", False, False, NEXT)
    page(200, SCRIPT, [("ETag", TAG)], (None, None), "content", True, False, SCRIPT)
    page(304, "", [("ETag", TAG)], (TAG, None), "not_modified", False, False, SCRIPT)
    rows = subprocess.check_output([sys.argv[1], "extract", output, "--css", "h1"], timeout=5)
    assert b"Private story 2" in rows

    baseline = cache.read_bytes()
    for server.reply in [
        (204, "", []), (206, "short", []), (404, "missing", []), (503, "unavailable", []),
        (304, "", [("ETag", '"other"')]), (200, "bad", [("ETag", "*")]),
        (200, "bad", [("ETag", TAG), ("ETag", TAG)]),
        (200, "bad", [("Last-Modified", "yesterday")]),
        (200, "bad", [("Content-Type", "application/json")]),
        (200, "bad", [("Content-Range", "bytes 0-2/6")]),
        (200, "bad", [("Cache-Control", "max-age=60, no-store")]),
        (200, "bad", [("Vary", "*")]), (200, "x" * 2097153, []),
    ]:
        run(error=True)
        assert cache.read_bytes() == baseline and output.read_text() == SCRIPT, server.reply[0]
    start = len(server.requests)
    for options in [dict(path="/different"), dict(path="/latest?key=other"),
                    dict(store=None), dict(out=cache), dict(out=work / ".private-state.lock"),
                    dict(extra=("--cookies", "jar")), dict(extra=("--renderer", "renderer")),
                    dict(extra=("--https-pool", "adapter")), dict(extra=("--cache", cache))]:
        run(error=True, **options)
    for data in [b"", b"{}", baseline + b" ", baseline.replace(b"Private story", b"Altered story"),
                 baseline.replace(b"private-tag", b"tampered-tag")]:
        cache.write_bytes(data)
        run(error=True)
        assert cache.read_bytes() == data
    cache.write_bytes(baseline)
    if os.name == "posix":
        for file in (cache, output):
            file.chmod(0o644)
            run(error=True)
            file.chmod(0o600)
            link = work / "alias"
            link.symlink_to(file)
            run(store=link, error=True)
            run(out=link, error=True)
            link.unlink()
            os.link(file, link)
            run(error=True)
            link.unlink()
    assert len(server.requests) == start
    assert cache.read_bytes() == baseline and output.read_text() == SCRIPT

    # An overlapping run refuses the busy cache before requesting robots.
    server.paused = True
    server.entered, server.resume = threading.Event(), threading.Event()
    server.reply = 304, "", []
    reports = []
    first = threading.Thread(target=lambda: reports.append(run()))
    first.start()
    try:
        assert server.entered.wait(timeout=5)
        start = len(server.requests)
        run(error=True)
        assert len(server.requests) == start
    finally:
        server.resume.set()
        first.join(timeout=10)
        server.paused = False
    assert reports and reports[0]["reason"] == "not_modified"

    server.redirect = "/private"
    server.reply = 200, FIRST, both
    run(error=True)
    assert server.requests[-1][0] == PATH
    server.redirect = "/item"
    assert run(out=None)["reason"] == "content"
    assert server.requests[-2:] == [(PATH, TAG, None), ("/item", None, None)]
    server.reply = 304, "", []
    assert run()["reason"] == "not_modified"
    assert output.read_text() == FIRST
    assert server.requests[-2:] == [(PATH, None, None), ("/item", TAG, DATE)]
    server.redirect = "/another"
    run(error=True)
    assert server.requests[-1] == ("/another", None, None)
    assert all(tag is modified is None for path, tag, modified in server.requests if path == "/robots.txt")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Service) as host, tempfile.TemporaryDirectory() as tmp:
        threading.Thread(target=host.serve_forever, daemon=True).start()
        try:
            exercise(host, Path(tmp))
        finally:
            host.shutdown()
    print("Conditional refresh checks passed")
