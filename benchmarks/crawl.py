"""Time complete, fresh-process scrapes of a local, deterministic site."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile
import threading
import time

from run import HERE, REPO, fixture

PAGES = 24
SIZE = 30
TRIALS = 11
CSS = "article.product a.title"
ROBOTS = b"User-agent: *\nAllow: /\n"
INDEX = "".join(f'<a href="/page/{i}">More</a>' for i in range(PAGES)).encode()


def site_data():
    pages = {"/robots.txt": ROBOTS, "/": INDEX}
    expected = []
    for i in range(PAGES):
        body, values = fixture(SIZE, "text")
        pages[f"/page/{i}"] = body.replace("Café".encode(), f"Café {i}".encode())
        expected.extend(value.replace("Café", f"Café {i}") for value in values)
    return pages, expected


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.seen.append(self.path)
        data = self.server.pages.get(self.path)
        if data is None:
            self.send_error(404)
            return
        self.send_response(200)
        kind = "text/plain" if self.path == "/robots.txt" else "text/html"
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)


def measure(site, folder):
    origin = f"http://127.0.0.1:{site.server_port}"
    go = Path(folder) / "loopback"
    subprocess.run(["go", "build", "-mod=readonly", "-o", go, "loopback/main.go"], cwd=HERE, check=True)
    commands = {
        "Blood Spider CLI": [REPO / "spider", "crawl", origin + "/", "--css", CSS, "--format", "jsonl",
                             "--jobs", "1", "--depth", "1", "--delay-ms", "0", "--retries", "0"],
        "urllib + Scrapling": [sys.executable, HERE / "loopback/client.py", origin],
        "fetch + Cheerio": ["node", HERE / "loopback/client.mjs", origin],
        "net/http + goquery": [go, origin],
    }
    rng = random.Random(104)
    pages, expected = site_data()
    site.pages = pages
    results = {key: [] for key in commands}
    for rnd in range(TRIALS + 1):
        order = list(commands)
        rng.shuffle(order)
        for name in order:
            site.seen = []
            start = time.perf_counter_ns()
            raw = subprocess.check_output(commands[name], cwd=folder, timeout=60,
                                          env=dict(os.environ, NO_PROXY="*", no_proxy="*"))
            duration = time.perf_counter_ns() - start
            if name == "Blood Spider CLI":
                rows = [json.loads(line) for line in raw.splitlines()]
                if any(not row["ok"] for row in rows):
                    raise ValueError("Unverified row")
                values = [row["data"]["value"] for row in rows]
            else:
                values = json.loads(raw)
            if values != expected or site.seen != list(pages):
                raise ValueError(f"Request order or output mismatch in {name}")
            if rnd:
                results[name].append(duration)
    return dict(pages=PAGES, values=len(expected), requests=len(pages), trials=TRIALS,
                cold_ns=results, median_ms={k: round(statistics.median(v)/1e6, 3) for k, v in results.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("local-crawl.json"))
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", 0), Site) as site, tempfile.TemporaryDirectory() as tmp:
        worker = threading.Thread(target=site.serve_forever, daemon=True)
        worker.start()
        try:
            data = measure(site, tmp)
        finally:
            site.shutdown()
            worker.join()
        print(data["median_ms"])
        args.out.write_text(json.dumps(data, indent=2) + "\n")
