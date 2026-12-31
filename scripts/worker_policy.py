"""Exercise per-origin worker policy reuse, expiration and failures on loopback."""

from collections import Counter
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import time

BINARY = Path(sys.argv[1]).resolve(strict=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        site = self.server
        site.count[self.path] += 1
        status = 200
        if self.path == "/robots.txt":
            turn = site.count[self.path]
            status, disallow = site.rules[min(turn - 1, len(site.rules) - 1)]
            body = f"User-agent: *\nDisallow: {disallow}\n"
        else:
            if site.pause:
                time.sleep(site.pause)
            body = f"<title>{self.path}</title>"
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body.encode("ascii"))


@contextmanager
def origin(*rules, pause=0):
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as site:
        site.count = Counter()
        site.rules = rules
        site.pause = pause
        site.url = f"http://127.0.0.1:{site.server_port}"
        thread = Thread(target=site.serve_forever, args=(.01,))
        thread.start()
        try:
            yield site
        finally:
            site.shutdown()
            thread.join()


def run(*groups, ttl=None, failures=0):
    with tempfile.TemporaryDirectory() as temp:
        command = [BINARY, "frontier"]
        folder = Path(temp) / "data"

        def call(action, *args, data="", code=0):
            result = subprocess.run([*command, action, folder, *args], text=True, input=data,
                                    capture_output=True, timeout=15, env={**os.environ, "no_proxy": "*"})
            assert result.returncode == code, (action, result)
            return result.stdout

        seeds = [site.url + path for site, paths in groups for path in paths]
        call("enqueue", data="\n".join(seeds) + "\n")
        args = [] if ttl is None else ["--robots-ttl-ms", str(ttl)]
        output = call("work", "--jobs", "1", "--delay-ms", "0", "--retries", "0", *args,
                      code=int(failures > 0))
        assert json.loads(output) == dict(processed=len(seeds), failed=failures)
        rows = list(map(json.loads, call("export").splitlines()))
        assert [row["url"] for row in rows] == seeds
        for row in rows:
            if not row["error"]:
                assert row["values"] == ["/" + row["url"].split("/")[-1]]
        for action in ("claim", "execute", "enqueue", "status"):
            call(action, "--robots-ttl-ms", "30", code=2)
        call("work", "--robots-ttl-ms", "3600001", code=2)


allow = (200, "/denied")
deny = (200, "/b")
for ttl in (None, 0):
    with origin(allow, deny) as a:
        run((a, ("/a", "/b")), ttl=ttl, failures=1)
        assert a.count == Counter({"/robots.txt": 2, "/a": 1})
with origin(allow) as a, origin(deny) as b:
    run((a, ("/a", "/b", "/denied")), (b, ("/a", "/b", "/denied")), ttl=60000, failures=2)
    assert a.count == Counter({"/robots.txt": 1, "/a": 1, "/b": 1})
    assert b.count == Counter({"/robots.txt": 1, "/a": 1, "/denied": 1})
with origin(allow, deny, pause=.025) as a:
    run((a, ("/a", "/b")), ttl=10, failures=1)
    assert a.count == Counter({"/robots.txt": 2, "/a": 1})
for status in (404, 410, 403, 503):
    with origin((status, ""), deny) as a:
        run((a, ("/a", "/b")), ttl=60000, failures=1 + int(status in (403, 503)))
        assert a.count["/robots.txt"] == 2 and not a.count["/b"]
with ExitStack() as stack:
    sites = [stack.enter_context(origin(allow)) for _ in range(12)]
    run(*[(site, ("/a", "/denied")) for site in sites], ttl=60000, failures=len(sites))
    assert all(s.count["/a"] == 1 and not s.count["/denied"] for s in sites)
print("Verified policy reuse, isolation, expiry, denied URLs, missing policies, errors and capacity")
