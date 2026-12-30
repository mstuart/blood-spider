"""Compare live extraction with exporting a committed Spider journal."""
import argparse
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter_ns

COUNT = 100
PAIRS = 10
SCHEMA = {"rows": "article", "fields": [
    {"name": "title", "css": "h1"},
    {"name": "price", "css": ".price", "type": "integer"},
]}
EXPECTED = {f"/products/{i}": {"title": f"Trail map {i}", "price": 495 + 25 * i}
            for i in range(COUNT)}
LINKS = "".join(f'<a href="{path}">Map</a>' for path in list(EXPECTED)[1:])
PAGES = {"/robots.txt": b"User-agent: *\nAllow: /\n"}
for path, product in EXPECTED.items():
    nav = LINKS if path == "/products/0" else ""
    PAGES[path] = (
        '<!doctype html><html><body><article>'
        f'<h1>{product["title"]}</h1><span class="price">{product["price"]}</span>'
        f'</article><nav>{nav}</nav></body></html>'
    ).encode()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.visits.append(self.path)
        if self.path not in PAGES:
            self.send_error(404)
            return
        body = PAGES[self.path]
        self.send_response(200)
        self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_rows(raw, origin):
    rows = [json.loads(line) for line in raw.splitlines()]
    actual = [(row["source"], row["data"]) for row in rows]
    require(actual == [(origin + path, data) for path, data in EXPECTED.items()], "wrong rows")
    require(all(row["ok"] and type(row["data"]["price"]) is int for row in rows),
            "unverified row or incorrect price type")
    normalized = [(url.removeprefix(origin), data) for url, data in actual]
    return sha256(json.dumps(normalized).encode()).hexdigest()


def summarize(report):
    times = {"live": [], "export": []}
    pairs = report["pairs"]
    require(len(pairs) == PAIRS, "wrong pair count")
    digest = sha256(json.dumps(list(EXPECTED.items())).encode()).hexdigest()
    for sample in [report["record"], *[s for pair in pairs for s in pair]]:
        mode = sample["mode"]
        require(sample["requests"] == (0 if mode == "export" else len(PAGES)), "request count")
        require(sample["rows_sha256"] == digest, "unexpected product data")
        require(sample["jsonl_sha256"] == report["record"]["jsonl_sha256"], "output changed")
        require(sample["ns"] > 0, "invalid duration")
    require(report["record"]["mode"] == "record", "missing recording")
    for i, pair in enumerate(pairs):
        require([s["mode"] for s in pair] == order(i), "wrong run order")
        for sample in pair:
            times[sample["mode"]].append(sample["ns"])
    audit = report["audit"]
    for key in ("pages", "covered", "rows", "verified"):
        require(audit[key] == COUNT, f"wrong audit {key}")
    require(all(audit[key] == 0 for key in ("pending", "failed", "skipped", "unmatched", "key_errors")),
            "incomplete audit")
    require([(f["name"], f["ok"]) for f in audit["fields"]] == [("title", COUNT), ("price", COUNT)],
            "wrong field counts")
    live, export = median(times["live"]), median(times["export"])
    return {"live_median_ms": round(live / 1e6, 3), "export_median_ms": round(export / 1e6, 3),
            "live_over_export": round(live / export, 2),
            "record_ms": round(report["record"]["ns"] / 1e6, 3)}


def order(i):
    return ["export", "live"] if i % 2 else ["live", "export"]


def measure(binary, root):
    version = subprocess.check_output([binary, "--version"], text=True).strip()
    schema, journal = root / "schema.json", root / "journal"
    schema.write_text(json.dumps(SCHEMA))
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        origin = f"http://127.0.0.1:{server.server_port}"
        crawl = ["crawl", origin + "/products/0", "--stream", "--limit", str(COUNT),
                 "--jobs", "1", "--depth", "1", "--delay-ms", "0", "--retries", "0"]
        commands = {"record": [*crawl, "--journal", journal], "live": crawl, "export": ["export", journal]}
        server.visits = []
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def run(mode, baseline=None):
            server.visits.clear()
            cmd = [binary, *commands[mode], "--schema", schema]
            start = perf_counter_ns()
            raw = subprocess.check_output(cmd, timeout=60)
            elapsed = perf_counter_ns() - start
            require(server.visits == ([] if mode == "export" else list(PAGES)), f"{mode} visit mismatch")
            require(baseline is None or raw == baseline, f"{mode} output changed")
            return raw, {"mode": mode, "ns": elapsed, "requests": len(server.visits),
                         "rows_sha256": check_rows(raw, origin), "jsonl_sha256": sha256(raw).hexdigest()}

        try:
            baseline, record = run("record")
            size = sum(file.stat().st_size for file in journal.iterdir() if file.is_file())
            for mode in order(1):
                run(mode, baseline)
            pairs = [[run(mode, baseline)[1] for mode in order(i)] for i in range(PAIRS)]
        finally:
            server.shutdown()
            thread.join()

    # A second check requires the saved result to survive loss of the origin.
    run("export", baseline)
    audit = json.loads(subprocess.check_output(
        [binary, "audit", journal, "--schema", schema, "--min-coverage", "100"], timeout=60))
    return {"version": version, "binary_sha256": sha256(binary.read_bytes()).hexdigest(),
            "system": platform.system(), "machine": platform.machine(), "python": platform.python_version(),
            "journal_bytes": size, "record": record, "pairs": pairs, "audit": audit}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spider", type=Path, default=Path("./spider"))
    parser.add_argument("--verify", action="store_true", help="check the bundled report without a server")
    args = parser.parse_args()
    if args.verify:
        result = json.loads(Path(__file__).with_name("results.json").read_text())
        require(summarize(result) == result["summary"], "summary mismatch")
        print("Verified saved counts, output digests, audit totals, and timings")
    else:
        with TemporaryDirectory() as tmp:
            result = measure(args.spider.resolve(), Path(tmp))
        result["summary"] = summarize(result)
        print(json.dumps(result, indent=2))
