"""Check the 32 MiB retained HTML limit and stateless streaming on loopback."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from network import KeepAlive, server

PATHS = [f"/page/{i}" for i in range(34)]
LINKS = "".join(f'<a href="{path}">Next</a>' for path in PATHS[1:]).encode()


class LargePages(KeepAlive):
    def do_GET(self):
        with self.server.lock:
            self.server.visits[self.path] += 1
        if self.path == "/robots.txt":
            data = b"User-agent: *\nAllow: /\n"
            kind = "text/plain"
        elif self.path in PATHS:
            # Exactly 1 MiB of decoded HTML, including links and comment delimiters.
            links = LINKS if self.path == PATHS[0] else b""
            data = (links + f"<h1>{self.path}</h1><!--".encode()).ljust(2**20 - 3, b"x") + b"-->"
            kind = "text/html"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    exe = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory() as folder, server(LargePages) as site:
        def crawl(*args):
            site.visits.clear()
            return subprocess.run(
                [exe, "crawl", site.url + PATHS[0], "--css", "h1", "--depth", "1",
                 "--limit", str(len(PATHS)), "--delay-ms", "0", "--retries", "0", *args],
                cwd=folder, env=dict(os.environ, NO_PROXY="*", no_proxy="*"),
                text=True, timeout=60, capture_output=True,
            )

        # A single job pinpoints the first page over the retained HTML budget.
        buffered = crawl("--jobs", "1")
        assert buffered.returncode == 2 and "CrawlError.Limit" in buffered.stderr, buffered.stderr
        assert not buffered.stdout
        assert site.visits == dict.fromkeys(["/robots.txt", *PATHS[:33]], 1), site.visits

        # Exercise several batches and a short final batch, without a state file.
        streamed = crawl("--jobs", "4", "--stream")
        assert streamed.returncode == 0, streamed.stderr
        assert site.visits == dict.fromkeys(["/robots.txt", *PATHS], 1), site.visits
        rows = [json.loads(line) for line in streamed.stdout.splitlines()]
        assert all(row["ok"] for row in rows)
        assert [(row["source"], row["data"]["value"]) for row in rows] == [
            (site.url + path, path) for path in PATHS
        ]
    print("Verified the buffered 32 MiB limit and all 34 streamed pages")


if __name__ == "__main__":
    main()
