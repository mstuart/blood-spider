"""Verify the complete pagination path, including checkpoints, against loopback."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

seen = []
cards = (Path(__file__).resolve().parents[1] / "examples/discover.html").read_text()
pages = {
    "/robots.txt": "User-agent: *\nDisallow: /private\n",
    "/1": """<base href="/p/"><link rel=next href="2">
        <a rel=next href="2#top">More</a><a href="/ignored">Next</a>
        <a rel="next nofollow" href="/ignored">Go</a>""",
    "/p/2": """<a aria-label="Next page" href="/3">→</a>
        <div hidden><a rel=next href="/ignored">Next</a></div>
        <a aria-disabled="true" rel=next href="/ignored">Go</a>""",
    "/3": '<a href="/1">Next</a>',
    "/ambiguous": '<a href="/ignored">Next page</a><a href="/3">Next</a>',
    "/restricted": '<a href="/private" rel=next>Go</a><a href="/ignored">Next</a>',
    "/catalog": cards,
    "/catalog?page=2": cards,
}


class Web(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        seen.append(self.path)
        payload = pages.get(self.path, "").encode()
        self.send_response(200 if payload else 404)
        self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def check(origin, state):
    def crawl(path, *flags, status=0):
        seen.clear()
        proc = subprocess.run([sys.argv[1], "crawl", origin + path, "--depth", "4",
                               "--delay-ms", "0", *flags], capture_output=True, text=True, timeout=15)
        assert proc.returncode == status, (flags, proc, seen)
        assert "/ignored" not in seen and "/private" not in seen, seen
        if status:
            return
        if "--stream" in flags:
            return [json.loads(line) for line in proc.stdout.splitlines()]
        return json.loads(proc.stdout)

    flags = ["--state", state]
    assert len(crawl("/1", "--paginate", *flags, "--limit", "1")) == 1
    saved = state.read_bytes()
    crawl("/1", *flags, "--resume", status=2)
    assert saved == state.read_bytes()
    rows = crawl("/1", "--paginate", *flags, "--resume")
    assert [(p["url"], p["depth"]) for p in rows] == [
        (origin + "/1", 0), (origin + "/p/2", 1), (origin + "/3", 2)]
    assert seen == ["/robots.txt", "/p/2", "/3"], seen
    for path in ("/ambiguous", "/restricted"):
        assert len(crawl(path, "--paginate")) == 1
    crawl("/1", "--paginate", "--follow", "a", status=2)
    assert not seen
    reports = crawl("/catalog", "--paginate", "--discover", "--stream")
    assert seen == ["/robots.txt", "/catalog", "/catalog?page=2"], seen
    assert [len(x["discovery"]["items"]) for x in reports] == [2, 2]


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Web) as server, tempfile.TemporaryDirectory() as tmp:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            check(f"http://127.0.0.1:{server.server_port}", Path(tmp) / "state.json")
        finally:
            server.shutdown()
            thread.join()
    print("Pagination passed including scope, cycles, discovery, stream and resume")
