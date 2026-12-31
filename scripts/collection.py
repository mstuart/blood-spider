"""Check single pages, streamed and buffered output, and offline collection replay."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread

CLI = Path(sys.argv[1]).resolve()
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/collection.html"
INDEX = EXAMPLE.read_text(encoding="utf-8")
TEXT = "Ferries\n\nWest Pier 08:30\n\nNorth Pier 09:15"
VALUE = {"text": TEXT, "blocks": 3, "region": "main"}
EMPTY = {"text": "", "blocks": 0, "region": "document"}
PAGES = {
    "/robots.txt": "User-agent: *\nAllow: /\n",
    "/": INDEX,
    "/west": "<main><p>East &amp; West</p></main>",
    "/north": '<nav><a href="/east">East</a></nav>',
    "/east": "<main><p>East Pier</p></main>",
}


def run(*args, status=0, data=None):
    p = subprocess.run([CLI, *args], capture_output=True, input=data, timeout=30)
    assert p.returncode == status, (args, p.returncode, p.stderr)
    return p.stdout.decode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.requests.append(self.path)
        raw = PAGES.get(self.path, "").encode()
        self.send_response(200 if raw else 404)
        self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def batch():
    good = json.dumps(INDEX).encode()
    large = json.dumps("x" * (2 * 1024 * 1024 + 1)).encode()
    frames = [good, b'""', b'false', b'"\xff"', b'"unterminated', large, good]
    rows = [json.loads(line) for line in run(
        "batch", "collection", data=b"\r\n".join(frames) + b"\r\n", status=1
    ).splitlines()]
    assert len(rows) == len(frames)
    assert rows[0] == rows[-1] == {"ok": True, "collection": VALUE}
    assert rows[1] == {"ok": False, "collection": EMPTY}
    assert rows[2:6] == [{"ok": False, "error": reason} for reason in
                         ("expected_string", "invalid_utf8", "invalid_json", "limit")]
    run("batch", "collection", data=good, status=2)
    run("batch", "collection", "extra", data=b"", status=2)


def check(folder):
    assert json.loads(run("collection", EXAMPLE)) == VALUE
    assert run("collection", EXAMPLE, "--text") == TEXT + "\n"
    out = folder / "departures file.txt"
    assert not run("collection", EXAMPLE, "--output", out, "--text")
    assert out.read_text(encoding="utf-8") == TEXT + "\n"
    out.write_text("<nav>Home</nav>", encoding="utf-8")
    assert not run("collection", out, "--text", status=1)
    assert json.loads(run("collection", out, status=1)) == EMPTY
    run("collection", out, "--output", out, status=2)
    assert out.read_bytes() == b"<nav>Home</nav>"
    out.write_bytes(b"\xff")
    run("collection", out, status=2)

    journal = folder / "saved site"
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as site:
        site.requests = []
        root = f"http://127.0.0.1:{site.server_port}"
        thread = Thread(target=site.serve_forever, daemon=True)
        thread.start()
        try:
            for bad in (["--articles"], ["--discover"], ["--css", "a"], ["--format", "csv"]):
                run("crawl", root, "--collections", *bad, status=2)
            assert not site.requests
            assert json.loads(run("collection", root)) == VALUE
            expected = [
                {"source": root + "/", "collection": VALUE},
                {"source": root + "/west", "collection":
                    {"text": "East & West", "blocks": 1, "region": "main"}},
                {"source": root + "/east", "collection":
                    {"text": "East Pier", "blocks": 1, "region": "main"}},
            ]
            for flags in ([], ["--format", "jsonl"], ["--stream", "--journal", journal]):
                site.requests.clear()
                raw = run("crawl", root, "--collections", "--delay-ms", "0", "--depth", "2", *flags)
                rows = [json.loads(line) for line in raw.splitlines()] if flags else json.loads(raw)
                assert rows == expected, rows
                assert root + "/north" not in raw and "/north" in site.requests
        finally:
            site.shutdown()
            thread.join()

    assert run("export", journal, "--collections") == raw
    run("export", journal, "--collections", "--discover", status=2)


batch()
with tempfile.TemporaryDirectory() as root_dir:
    check(Path(root_dir))
print("Collection CLI, framing, HTTP, crawl and offline journal replay passed")
