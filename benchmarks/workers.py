"""Compare one-shot and persistent local pipeline workers on Linux loopback."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
import os
from pathlib import Path
import platform
import random
import re
import sqlite3
from statistics import median
import subprocess
import sys
import tempfile
import threading
from time import perf_counter_ns, sleep

HERE = Path(__file__).resolve().parent
PUBLISHED = HERE / "throughput/results.json"
CASES = ("one-shot-1", "persistent-1", "one-shot-4", "persistent-4")
SEEDS, PRODUCTS, TRIALS = 128, 8, 20
LONG_RUN = 2048
INTERVAL_MS = 5
ROBOTS = "/robots.txt"
PIPELINE = [sys.executable, "-m", "pipeline"]
SETTINGS = {
    "schema": {
        "rows": "article.product", "key": "sku",
        "fields": [
            {"name": "sku", "css": ":scope", "attr": "data-sku"},
            {"name": "title", "css": "a.title"},
            {"name": "link", "css": "a.title", "attr": "href"},
            {"name": "price", "css": ".price", "witness": "[itemprop=price]", "type": "number"},
        ],
    },
    "stages": [{"op": "lower", "field": "title"}],
    "crawl": {"limit": 1, "depth": 0, "delay_ms": 0, "retries": 0},
    "max_attempts": 1, "per_origin": 4,
}


def fixture(count, origin=""):
    pages = {ROBOTS: b"User-agent: *\nDisallow: /private/\n"}
    records = []
    for n in range(count):
        path = f"/catalog/{n:05}"
        html = ['<!doctype html><a class="title" href="/private/">Decoy</a>']
        for j in range(n * PRODUCTS, (n + 1) * PRODUCTS):
            sku = f"SKU-{j:06}"
            price = f"{10 + j % 90}.{j % 100:02}"
            html.append(f'<article class="product" data-sku="{sku}">'
                        f'<a class="title" href="/item/{j}">Café &amp; Tea {j}</a>'
                        f'<span class="price" itemprop="price">{price}</span></article>')
            data = dict(sku=sku, title=f"café & tea {j}", link=f"/item/{j}", price=float(price))
            records.append(dict(key=sku, source=origin + path, data=data))
        pages[path] = "".join(html).encode()
    return pages, records


def fingerprint(count):
    pages, records = fixture(count)
    bodies = sha256(b"".join(pages.values())).hexdigest()
    rows = sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()
    return dict(seeds=count, records=len(records), bodies_sha256=bodies, rows_sha256=rows,
                response_bytes=sum(map(len, pages.values())) + (count - 1) * len(pages[ROBOTS]))


class Catalog(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def parse_request(self):
        valid = super().parse_request()
        path = self.path if valid and self.command == "GET" else "<invalid request>"
        self.server.log.append((path, perf_counter_ns()))
        return valid

    def do_GET(self):
        body = self.server.pages.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        kind = "text/plain" if self.path == ROBOTS else "text/html"
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def serve(count):
    with HTTPServer(("127.0.0.1", 0), Catalog) as site:
        origin = f"http://127.0.0.1:{site.server_port}"
        site.pages, site.expected = fixture(count, origin)
        site.log = []
        site.urls = [{"url": origin + path} for path in site.pages if path != ROBOTS]
        thread = threading.Thread(target=site.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            yield site
        finally:
            site.shutdown()
            thread.join()


def snapshot(root, existing):
    # Some Linux builds omit /proc/PID/task/TID/children. Scan only processes
    # started since launch, including children that start a new session.
    children = defaultdict(list)
    rss = {}
    for pid in set(os.listdir("/proc")) - existing:
        if not pid.isdigit():
            continue
        try:
            stat = Path(f"/proc/{pid}/stat").read_bytes().rsplit(b") ", 1)[1].split()
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        children[int(stat[1])].append(int(pid))  # PPid, field 4
        rss[int(pid)] = int(stat[21])            # resident pages, field 24
    tree = [root]
    for pid in tree:
        tree.extend(children[pid])
    kib = os.sysconf("SC_PAGE_SIZE") // 1024
    return (rss.get(root, 0) * kib, sum(rss[pid] for pid in tree[1:]) * kib,
            [pid for pid in children[root] if rss[pid] > 0])


def profile(command, repo):
    existing = set(os.listdir("/proc"))
    seen, samples = set(), []
    start = perf_counter_ns()
    with subprocess.Popen(command, cwd=repo) as process:
        try:
            while process.poll() is None:
                parent, descendants, pids = snapshot(process.pid, existing)
                elapsed = (perf_counter_ns() - start) // 1000
                if parent:
                    seen.update(pids)
                    samples.append([elapsed, parent, descendants])
                if elapsed > 180_000_000:
                    raise TimeoutError("worker memory run exceeded three minutes")
                sleep(INTERVAL_MS / 1000)
        finally:
            if process.poll() is None:
                process.kill()
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, command)
    return dict(children_seen=len(seen), rss=samples)


def check(site, db, repo):
    paths = Counter(path for path, _ in site.log)
    count = len(site.urls)
    expected = Counter(site.pages.keys())
    expected[ROBOTS] = count
    if paths != expected:
        raise ValueError(f"unexpected requests: extra {paths - expected}, missing {expected - paths}")
    balance = 0
    for path, _ in site.log:
        balance += 1 if path == ROBOTS else -1
        if balance < 0:
            raise ValueError("page fetched before robots check")
    status = json.loads(subprocess.check_output([*PIPELINE, "status", db], cwd=repo, timeout=30))
    status.setdefault("conflicts", 0)  # Historical benchmark packages predate conflict tracking.
    if status != dict(done=count, records=len(site.expected), attempts=count, queued=0, leased=0,
                      failed=0, filtered=0, duplicates=0, conflicts=0, errors=[]):
        raise ValueError(f"unexpected queue status: {status}")
    raw = subprocess.check_output([*PIPELINE, "export", db], cwd=repo, timeout=30)
    rows = [json.loads(line) for line in raw.splitlines()]
    for actual, wanted in zip(rows, site.expected, strict=True):
        if actual != wanted:
            raise ValueError(f"exported {actual}, expected {wanted}")
    return dict(requests=len(site.log), records=len(rows), attempts=status["attempts"])


def run(args, site, case, memory=False):
    with tempfile.TemporaryDirectory() as temp:
        db, plan = Path(temp, "queue.db"), Path(temp, "plan.json")
        plan.write_text(json.dumps(dict(SETTINGS, seeds=site.urls)))
        subprocess.check_output([*PIPELINE, "init", db, plan], cwd=args.repo, timeout=30)
        command = [*PIPELINE, "work", db, "--workers", case.split("-")[-1], "--spider", args.spider]
        if case.startswith("persistent"):
            command.append("--persistent")
        site.log.clear()
        if memory:
            row = profile(command, args.repo)
        else:
            start = perf_counter_ns()
            subprocess.run(command, cwd=args.repo, check=True, stdout=subprocess.PIPE, timeout=120)
            row = dict(elapsed_ns=perf_counter_ns() - start)
        row.update(check(site, db, args.repo))
        row["request_span_ns"] = site.log[-1][1] - site.log[0][1]
        return row


def order(trials):
    rng = random.Random(404)
    return [rng.sample(CASES, len(CASES)) for _ in range(trials + 1)]


def summarize(samples, profiles):
    result = {}
    for case, runs in samples.items():
        elapsed = sorted(row["elapsed_ns"] for row in runs)
        rates = [row["attempts"] * 1e9 / row["elapsed_ns"] for row in runs]
        peaks = [max(p + c for _, p, c in r["rss"]) for r in profiles[case]]
        result[case] = dict(
            seeds_per_s=round(median(rates), 2), records_per_s=round(PRODUCTS * median(rates), 2),
            p50_ms=round(median(elapsed) / 1e6, 3),
            p95_ms=round(elapsed[math.ceil(.95 * len(runs)) - 1] / 1e6, 3),
            request_span_ms=round(median(row["request_span_ns"] for row in runs) / 1e6, 3),
            median_peak_kib=median(peaks),
        )
    return result


def verify(data, quick=False):
    trials, count, repeats = (1, 32, 1) if quick else (TRIALS, SEEDS, 3)
    sizes = [count] if quick else [count, LONG_RUN]
    if (data["fixtures"] != [fingerprint(n) for n in sizes] or data["settings"] != SETTINGS
            or data["order"] != order(trials) or data["interval_ms"] != INTERVAL_MS):
        raise ValueError("fixture, plan, sampling interval or round order changed")
    if not quick and data["version"] != "spider 0.4.0":
        raise ValueError("expected the 0.4.0 binary")
    for group, cases, length, size in [
        ("samples", CASES, trials, count), ("profiles", CASES, repeats, count),
        ("endurance", [] if quick else ["persistent-1", "persistent-4"], 1, LONG_RUN),
    ]:
        if set(data[group]) != set(cases):
            raise ValueError(f"{group}: wrong set of cases")
        for case, runs in data[group].items():
            if len(runs) != length:
                raise ValueError(f"{case}: wrong number of {group}")
            for row in runs:
                if (row["requests"] != 2 * size or row["records"] != PRODUCTS * size
                        or row["attempts"] != size or row["request_span_ns"] <= 0):
                    raise ValueError(f"{case}: incomplete {group}")
                if group == "samples":
                    if row["elapsed_ns"] <= row["request_span_ns"]:
                        raise ValueError(f"{case}: invalid duration")
                else:
                    last = 0
                    for us, parent, children in row["rss"]:
                        if not (us > last and parent > 0 and children >= 0):
                            raise ValueError(f"{case}: invalid RSS sample")
                        last = us
                    if not (0 < row["children_seen"] <= size and any(c for _, _, c in row["rss"])):
                        raise ValueError(f"{case}: no usable child RSS")
    if data["summary"] != summarize(data["samples"], data["profiles"]):
        raise ValueError("summary differs from raw samples")


def measure(args):
    count, trials, repeats = (32, 1, 1) if args.quick else (SEEDS, TRIALS, 3)
    version = subprocess.check_output([args.spider, "--version"], text=True).strip()
    if not args.quick and version != "spider 0.4.0":
        raise ValueError("expected the 0.4.0 binary")
    cpu = next((line.partition(":")[2].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith("model name")), platform.machine())
    files = sorted((args.repo / "pipeline").glob("*.py"))
    if not files:
        raise ValueError("expected pipeline/ under --repo")
    quota = Path("/sys/fs/cgroup/cpu.max")
    samples = {case: [] for case in CASES}
    profiles = {case: [] for case in CASES}
    data = dict(platform=platform.platform(), cpu=cpu, python=platform.python_version(),
                sqlite=sqlite3.sqlite_version, cpu_max=quota.read_text().strip() if quota.exists() else None,
                version=version, binary_sha256=sha256(args.spider.read_bytes()).hexdigest(),
                pipeline_sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in files},
                fixtures=[fingerprint(count)], settings=SETTINGS, interval_ms=INTERVAL_MS,
                order=order(trials), samples=samples, profiles=profiles, endurance={})
    with serve(count) as site:
        for number, cases in enumerate(data["order"]):
            for case in cases:
                row = run(args, site, case)
                if number:
                    samples[case].append(row)
            print(f"Completed round {number}/{trials}", flush=True)
        for i in range(repeats):
            for case in data["order"][i]:
                profiles[case].append(run(args, site, case, memory=True))
            print(f"Completed memory pass {i + 1}/{repeats}", flush=True)
    if not args.quick:
        data["fixtures"].append(fingerprint(LONG_RUN))
        with serve(LONG_RUN) as site:
            for case in ("persistent-1", "persistent-4"):
                data["endurance"][case] = [run(args, site, case, memory=True)]
                print(f"Completed {case} endurance run", flush=True)
    data["summary"] = summarize(samples, profiles)
    verify(data, args.quick)
    return data


def serialize(report):
    # Each RSS sample is one triple. Keep it on one line for human review.
    raw = json.dumps(report, indent=2)
    return re.sub(r"\[\s+(\d+),\s+(\d+),\s+(\d+)\s+\]", r"[\1, \2, \3]", raw) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="directory containing pipeline/")
    parser.add_argument("--spider", type=Path, default=Path("spider"), help="relative to --repo")
    parser.add_argument("--out", type=Path, default=HERE / "local-workers.json")
    parser.add_argument("--quick", action="store_true", help="smoke test with 32 seeds")
    parser.add_argument("--verify", nargs="?", type=Path, const=PUBLISHED, help="check stored samples")
    args = parser.parse_args()
    if args.verify:
        verify(json.loads(args.verify.read_text()), args.quick)
        print("Verified worker fixtures, sample counts, durations, RSS and summaries")
    else:
        args.spider = (args.repo / args.spider).resolve(strict=True)
        report = measure(args)
        print(json.dumps(report["summary"], indent=2))
        args.out.write_text(serialize(report))
