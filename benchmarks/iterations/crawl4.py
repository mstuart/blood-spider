import json
import os
import subprocess
import sys
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scrapy import __version__
from scrapy.utils._compression import _DecompressionMaxSizeExceeded, _inflate

page = b"<p>Sale</p>"
wrapped = zlib.compress(page)
limit = 2 * 1024 * 1024
cases = {
    "raw": (zlib.compress(page, wbits=-15), page.decode()),
    "stored": (zlib.compress(page, level=0, wbits=-15), page.decode()),
    "wrapped": (wrapped, page.decode()),
    "bad-checksum": (wrapped[:-1] + bytes([wrapped[-1] ^ 1]), "invalid"),
    "one-byte-over": (zlib.compress(b"x" * (limit + 1), wbits=-15), "limit"),
    "oversize": (zlib.compress(b"x" * (limit + 1024), wbits=-15), "limit"),
}


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        data = b""
        if self.path != "/robots.txt":
            self.send_header("Content-Encoding", "deflate")
            data = payload
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


with ThreadingHTTPServer(("127.0.0.1", 0), Site) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    result = {}
    for name, (payload, expected) in cases.items():
        try:
            decoded = _inflate(payload, max_size=limit)
            ref = decoded.decode() if len(decoded) < 80 else f"returned {len(decoded)} bytes"
        except zlib.error:
            ref = "invalid"
        except _DecompressionMaxSizeExceeded:
            ref = "limit"
        run = subprocess.run(
            [sys.argv[1], "fetch", origin + "/", "--delay-ms", "0", "--retries", "0"],
            capture_output=True,
            check=False,
            env=dict(os.environ, no_proxy="*", NO_PROXY="*"),
            timeout=10,
        )
        value = (
            run.stdout.strip()[:40].decode()
            if run.returncode == 0
            else (
                "invalid"
                if b"Content" in run.stderr
                else "limit"
                if b"Limit" in run.stderr
                else run.stderr.decode()
            )
        )
        result[name] = {"spider": value, "scrapy": ref, "expected": expected}
    server.shutdown()
    scores = {
        impl: sum(row[impl] == row["expected"] for row in result.values()) for impl in ("spider", "scrapy")
    }
    print(
        json.dumps({"scores": scores, "total": len(cases), "scrapy_version": __version__, "cases": result})
    )
