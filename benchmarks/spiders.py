"""Compare sequential spider processes on identical HTTP/1.1 and HTTPS sites."""
import argparse
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import random
import re
import ssl
from statistics import median
import subprocess
import sys
import tempfile
import threading
import time

from crawl import CSS, PAGES, SIZE, TRIALS, site_data
from run import HERE, REPO

DIR = HERE / "real_spider"
SEED = 504
CASES = ("http-baseline", "http-current", "http-scrapling",
         "https-baseline", "https-current", "https-baseline-pool", "https-pool", "https-scrapling")
VERSIONS = {"baseline": "spider 0.3.0", "current": "spider 0.4.0", "scrapling": "0.5.4"}
BINARIES = ("baseline", "current", "pool", "baseline_pool")


def order(trials, cases=CASES):
    rng = random.Random(SEED)
    for _ in range(trials + 1):  # first round warms filesystem caches
        yield rng.sample(cases, len(cases))


def fixture_info():
    pages, titles = site_data()
    return {
        "requests": list(pages), "pages": PAGES, "titles": len(titles), "css": CSS,
        "body_bytes": sum(map(len, pages.values())),
        "bodies_sha256": hashlib.sha256(b"".join(pages.values())).hexdigest(),
        "titles_sha256": hashlib.sha256("\n".join(titles).encode()).hexdigest(),
    }


class Site(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True  # send the body without waiting for ACKs on headers

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.seen.append((self.path, time.perf_counter_ns(), self.headers.get("User-Agent")))
        data = self.server.pages.get(self.path)
        if data is None:
            self.send_error(404)
            return
        self.send_response(200)
        kind = "text/plain" if self.path == "/robots.txt" else "text/html"
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Server(ThreadingHTTPServer):
    connections = 0

    def get_request(self):
        sock, addr = super().get_request()
        self.connections += 1
        return sock, addr


@contextmanager
def serve(pages, tls=None):
    with Server(("127.0.0.1", 0), Site) as site:
        site.pages = pages
        site.seen = []
        if tls:
            site.socket = tls.wrap_socket(site.socket, server_side=True)
        worker = threading.Thread(target=site.serve_forever, daemon=True)
        worker.start()
        try:
            yield site
        finally:
            site.shutdown()
            worker.join()


def certificate(folder):
    key, cert = folder / "key.pem", folder / "cert.pem"
    subprocess.run([
        "openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
        "-nodes", "-days", "1", "-subj", "/CN=loopback", "-addext", "subjectAltName=IP:127.0.0.1",
        "-keyout", key, "-out", cert,
    ], check=True)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    return tls, str(cert)


def run(case, sites, args, folder, env, titles):
    scheme, engine = case.split("-", 1)
    site = sites[scheme]
    origin = f"{scheme}://127.0.0.1:{site.server_port}"
    if engine == "scrapling":
        command = [sys.executable, DIR / "client.py", origin + "/"]
    else:
        baseline = engine in ("baseline", "baseline-pool")
        exe = args.baseline if baseline else args.current
        command = [exe, "crawl", origin + "/", "--css", CSS, "--format", "jsonl",
                   "--jobs", "1", "--depth", "1", "--delay-ms", "0", "--retries", "0"]
        if engine in ("baseline-pool", "pool"):
            command.extend(["--https-pool", args.baseline_pool if baseline else args.pool])

    site.seen.clear()
    before = site.connections
    start = time.perf_counter_ns()
    raw = subprocess.check_output(command, cwd=folder, env=env, timeout=60)
    elapsed = time.perf_counter_ns() - start

    if [path for path, _, _ in site.seen] != list(site.pages):
        raise ValueError(f"{case}: unexpected request sequence {site.seen!r}")
    if engine == "scrapling" and any(agent != "Scrapling-Loopback" for _, _, agent in site.seen):
        raise ValueError("Scrapling must identify itself on every request")
    rows = [json.loads(line) for line in raw.splitlines()]
    if engine != "scrapling" and any(row["ok"] is not True for row in rows):
        raise ValueError(f"{case}: failed validation")
    expected = [(f"{origin}/page/{i // SIZE}", title) for i, title in enumerate(titles)]
    if [(row["source"], row["data"]["value"]) for row in rows] != expected:
        raise ValueError(f"{case}: source or title mismatch ({len(rows)} rows)")

    return dict(cold_ns=elapsed, request_span_ns=site.seen[-1][1] - site.seen[0][1],
                connections=site.connections - before, requests=len(site.seen),
                titles=len(rows), stdout_bytes=len(raw))


def summarize(samples):
    return {case: {
        "cold_ms": round(median(row["cold_ns"] for row in rows) / 1e6, 3),
        "request_span_ms": round(median(row["request_span_ns"] for row in rows) / 1e6, 3),
        "connections": median(row["connections"] for row in rows),
    } for case, rows in samples.items()}


def check_versions(versions, expected=VERSIONS):
    for key, value in expected.items():
        if versions[key] != value:
            raise ValueError(f"Expected {key} version {value}")


def verify(data, trials=TRIALS, *, archived=False):
    cases, binaries, versions = CASES, BINARIES, VERSIONS
    if archived:  # The 0.3.0 comparison used 0.2.0, which had no HTTPS pool.
        cases = tuple(case for case in CASES if case != "https-baseline-pool")
        binaries = ("baseline", "current", "pool")
        versions = {"baseline": "spider 0.2.0", "current": "spider 0.3.0", "scrapling": "0.5.4"}
    check_versions(data["versions"], versions)
    hashes = data["binary_sha256"]
    if set(hashes) != set(binaries) or not all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values()):
        raise ValueError("Missing or invalid binary hash")
    samples = data["samples"]
    if data["fixture"] != fixture_info() or data["order"] != list(order(trials, cases)):
        raise ValueError("Fixture or execution order changed")
    if set(samples) != set(cases) or data["summary"] != summarize(samples):
        raise ValueError("Missing case or inconsistent median")
    for case, rows in samples.items():
        if len(rows) != trials:
            raise ValueError(f"{case}: missing trial")
        for row in rows:
            if not (0 < row["request_span_ns"] < row["cold_ns"] and row["stdout_bytes"] > 0
                    and 1 <= row["connections"] <= row["requests"] == PAGES + 2
                    and row["titles"] == PAGES * SIZE):
                raise ValueError(f"{case}: invalid trial")


def measure(args, folder):
    def output(*cmd):
        return subprocess.check_output(cmd, text=True).strip().splitlines()[0]

    versions = {pkg: version(pkg) for pkg in ("scrapling", "curl-cffi", "lxml", "anyio", "protego")}
    versions.update(python=platform.python_version(), tls_server=ssl.OPENSSL_VERSION,
                    python_curl=output(sys.executable, "-c", "import curl_cffi; print(curl_cffi.__curl_version__)"),
                    curl=output("curl", "-V"), baseline=output(args.baseline, "--version"),
                    current=output(args.current, "--version"))
    check_versions(versions)
    hashes = {name: hashlib.sha256(Path(getattr(args, name)).read_bytes()).hexdigest()
              for name in BINARIES}

    pages, titles = site_data()
    tls, cert = certificate(folder)
    env = dict(os.environ, NO_PROXY="*", no_proxy="*", SSL_CERT_FILE=cert, CURL_CA_BUNDLE=cert)
    trials = 1 if args.quick else TRIALS
    samples = {case: [] for case in CASES}
    rounds = list(order(trials))
    with serve(pages) as http, serve(pages, tls) as https:
        for number, cases in enumerate(rounds):
            for case in cases:
                row = run(case, {"http": http, "https": https}, args, folder, env, titles)
                if number:
                    samples[case].append(row)
            print(f"Completed round {number}/{trials}", flush=True)

    cpuinfo = Path("/proc/cpuinfo")
    cpu = platform.machine()
    if cpuinfo.exists():
        cpu = next((line.partition(":")[2].strip() for line in cpuinfo.read_text().splitlines()
                    if line.startswith("model name")), cpu)
    data = dict(platform=platform.platform(), cpu=cpu, versions=versions, binary_sha256=hashes,
                fixture=fixture_info(), order=rounds, summary=summarize(samples), samples=samples)
    verify(data, trials)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=os.path.abspath, help="Path to the v0.3.0 executable")
    parser.add_argument("--baseline-pool", type=os.path.abspath,
                        help="Path to v0.3.0 spider-pool (defaults to the directory of --baseline)")
    parser.add_argument("--current", type=os.path.abspath, default=REPO / "spider")
    parser.add_argument("--pool", type=os.path.abspath, default=REPO / "spider-pool")
    parser.add_argument("--quick", action="store_true", help="One measured round")
    parser.add_argument("--out", type=Path, default=HERE / "local-spiders.json")
    parser.add_argument("--verify", action="store_true", help="Check the published samples without running spiders")
    args = parser.parse_args()
    if args.verify:
        verify(json.loads((DIR / "results.json").read_text()))
        print("Verified HTTP and HTTPS spider samples and medians")
    else:
        if not args.baseline:
            parser.error("Provide --baseline /path/to/v0.3.0/spider")
        if not args.baseline_pool:
            args.baseline_pool = Path(args.baseline).with_name("spider-pool")
        if Path(args.baseline_pool).resolve() == Path(args.pool).resolve():
            parser.error("Provide separate v0.3.0 and v0.4.0 helpers with --baseline-pool and --pool")
        with tempfile.TemporaryDirectory() as tmp:
            data = measure(args, Path(tmp))
        print(json.dumps(data["summary"], indent=2))
        args.out.write_text(json.dumps(data, indent=2) + "\n")
