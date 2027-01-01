#!/usr/bin/env python3
"""Compare two local frontier workers against the same HTTPS helper and origin."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import platform
import random
import resource
import sqlite3
import ssl
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from https import Origin, environment, tls_server

PAGES = 1024
PAIRS = 8
JOBS = (4, 16)
CASES = ("before", "after")
SEED = 4100
OPTIONS = ["--css", "title", "--delay-ms", "0", "--retries", "0", "--robots-ttl-ms", "0"]
# Only the published 0.41 report used this runner and release-specific pool test.
REPORT_041 = "4f740a41e0ebfb9ce843f0deb0503becc918af17576eec995df58a1bcdce550e"
SOURCES_041 = {
    "benchmarks/frontier_https/run.py": "97de1a87377ba221a67a626631ba13a8af6d50653790e4ae7643d88bafbd87c6",
    "pool/test.py": "1f14b3d2b3980cf3e19399afcde6bda16a79126df3482c8427e8f56e6a8c1c06",
}


def check(actual, expected, name):
    if actual != expected:
        raise ValueError(f"{name}: expected {str(expected)[:250]}, got {str(actual)[:250]}")


def schedule():
    # Balance CLI order within each job count and job order within rounds.
    rng = random.Random(SEED)
    orders = []
    for _ in range(3):
        flips = [False, True] * (PAIRS // 2)
        rng.shuffle(flips)
        orders.append(flips)
    for i in range(PAIRS):
        for jobs in reversed(JOBS) if orders[0][i] else JOBS:
            for case in reversed(CASES) if orders[1 + JOBS.index(jobs)][i] else CASES:
                yield i + 1, jobs, case


class TimedOrigin(Origin):
    def do_GET(self):
        with self.server.lock:
            self.server.requests.append((self.path, perf_counter_ns()))
        self.respond(self.server, self.path)


def instrument(site):
    site.policy = b"User-agent: *\nDisallow: /blocked\n"
    site.compress = False
    site.requests = []
    site.accepts = 0
    accept = site.get_request

    def counted_accept():
        connection = accept()
        with site.lock:
            site.accepts += 1
        return connection

    site.get_request = counted_accept


def paths(pages):
    return [f"/p{i:04d}" for i in range(1, pages + 1)]


def expected_export(origin, pages):
    for index, path in enumerate(paths(pages), 1):
        row = dict(id=index, url=origin + path, status=200, error="", redirect="", values=[path], links=[])
        yield json.dumps(row, separators=(",", ":")).encode() + b"\n"


def check_requests(requests, pages, jobs):
    check(len(requests), pages + pages // jobs, "GET count")
    span = 0
    urls = paths(pages)
    for i in range(0, pages, jobs):
        pos = i + i // jobs
        robots, start = requests[pos]
        check(robots, "/robots.txt", f"policy before page {i + 1}")
        batch = requests[pos + 1:pos + 1 + jobs]
        check(sorted(path for path, _ in batch), urls[i:i + jobs], f"lease at page {i + 1}")
        span += batch[-1][1] - start
    return span


def check_database(db_path, origin, pages, jobs):
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
        check(db.execute("PRAGMA quick_check").fetchall(), [("ok",)], "SQLite integrity")
        check(db.execute("SELECT origin, ticket, active, ready FROM origins").fetchall(),
              [(origin, pages // jobs, 0, 0)], "completed leases")
        tasks = db.execute("SELECT id, state, ticket FROM queue ORDER BY id").fetchall()
        check(tasks, [(i + 1, 1, i // jobs + 1) for i in range(pages)], "committed tasks")


def trial(site, binary, helper, directory, pages, jobs, case, pair):
    root = Path(directory)
    starts = root / "starts"
    env = environment(HOME=directory, PATH=directory, CURL_CA_BUNDLE=site.ca,
                      HELPER=str(helper), STARTS=str(starts))
    pool = helper
    if pair == 0:
        # Count process starts in a separate preflight to avoid timing a shell
        # launch and a file write for each lease in the older worker.
        pool = root / "count"
        pool.write_text('#!/bin/sh\necho "$$" >> "$STARTS" || exit 1\nexec "$HELPER"\n')
        pool.chmod(0o700)

    def cli(action, *args, data=b""):
        proc = subprocess.run([binary, "frontier", action, "queue", *args], cwd=root,
                              env=env, input=data, capture_output=True, timeout=120)
        if proc.returncode or proc.stderr:
            raise RuntimeError(f"{binary} {action} exited {proc.returncode}: {proc.stderr[:500]!r} {proc.stdout[:500]!r}")
        return proc.stdout

    seeds = "".join(site.url + path + "\n" for path in paths(pages)).encode()
    check(json.loads(cli("enqueue", data=seeds)), dict(submitted=pages), "submitted")
    check(json.loads(cli("status")), dict(pending=pages, succeeded=0, failed=0, leased=0), "initial queue")
    with site.lock:
        site.requests.clear()
        site.accepts = 0

    # The fixture runs in Python threads. Only the work command and its
    # reaped descendants contribute to the change in RUSAGE_CHILDREN.
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = perf_counter_ns()
    output = cli("work", "--jobs", str(jobs), "--limit", str(pages), "--https-pool", pool, *OPTIONS)
    wall = perf_counter_ns() - start
    after = resource.getrusage(resource.RUSAGE_CHILDREN)

    check(json.loads(output), dict(processed=pages, failed=0), "work")
    with site.lock:
        span = check_requests(site.requests, pages, jobs)
        accepts = site.accepts
    check_database(root / "queue" / "frontier.db", site.url, pages, jobs)
    check(json.loads(cli("status")), dict(pending=0, succeeded=pages, failed=0, leased=0), "final queue")
    exported = cli("export")
    for i, (row, expected) in enumerate(zip(exported.splitlines(keepends=True),
                                            expected_export(site.url, pages), strict=True), 1):
        check(row, expected, f"export row {i}")
    record = dict(pair=pair, jobs=jobs, case=case, tls_accepts=accepts,
                  robots=pages // jobs, succeeded=pages, export_sha256=sha256(exported).hexdigest())
    if pair == 0:
        record["helper_starts"] = len(starts.read_text().splitlines())
    else:
        record.update(wall_ns=wall, robots_to_last_get_ns=span,
                      user_us=round((after.ru_utime - before.ru_utime) * 1e6),
                      system_us=round((after.ru_stime - before.ru_stime) * 1e6))
    validate(record, site.url, pages)
    return record


def validate(row, origin, pages):
    jobs = row["jobs"]
    check(row["robots"], pages // jobs, "robots")
    check(row["succeeded"], pages, "pages")
    check(row["export_sha256"], sha256(b"".join(expected_export(origin, pages))).hexdigest(), "export")
    minimum = pages // jobs if row["case"] == "before" else 1
    if not minimum <= row["tls_accepts"] <= pages + pages // jobs:
        raise ValueError("invalid TLS connection count")
    if row["pair"] == 0:
        check(row["helper_starts"], minimum, "helper starts")
    elif not (0 < row["robots_to_last_get_ns"] < row["wall_ns"] and
              min(row["user_us"], row["system_us"]) >= 0 and row["user_us"] + row["system_us"] > 0):
        raise ValueError("invalid measurement")


def summarize(rows):
    result = {}
    for jobs in JOBS:
        cases = {case: [r for r in rows if r["jobs"] == jobs and r["case"] == case] for case in CASES}
        group = result[str(jobs)] = {}
        for metric, read in {
            "wall_ms": lambda r: r["wall_ns"] / 1e6,
            "cpu_ms": lambda r: (r["user_us"] + r["system_us"]) / 1e3,
            "robots_to_last_get_ms": lambda r: r["robots_to_last_get_ns"] / 1e6,
            "tls_accepts": lambda r: r["tls_accepts"],
        }.items():
            old, new = ([read(row) for row in cases[case]] for case in CASES)
            ratios = [a / b for a, b in zip(old, new, strict=True)]
            group[metric] = dict(before=round(median(old), 3), after=round(median(new), 3),
                                 paired_before_over_after=round(median(ratios), 4),
                                 after_wins=sum(x > 1 for x in ratios))
    return result


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def config():
    return dict(pages=PAGES, pairs=PAIRS, seed=SEED, jobs=list(JOBS), work_options=OPTIONS,
                sources={p: digest(ROOT / p) for p in
                         ("benchmarks/frontier_https/run.py", "scripts/https.py", "pool/test.py")})


def throttles():
    stat = Path("/sys/fs/cgroup/cpu.stat")
    if stat.is_file():
        for line in stat.read_text().splitlines():
            if line.startswith("nr_throttled "):
                return int(line.split()[1])


def host_info():
    quota = Path("/sys/fs/cgroup/cpu.max")
    return dict(platform=platform.platform(), python=platform.python_version(),
                tls=ssl.OPENSSL_VERSION, tempdir=tempfile.gettempdir(),
                cpu_max=quota.read_text().strip() if quota.is_file() else None)


def verify(report, report_digest=None):
    protocol = config()
    if report_digest == REPORT_041:
        protocol["sources"].update(SOURCES_041)
    check(report["config"], protocol, "protocol")
    files = report["binaries_sha256"]
    for name in (*CASES, "pool"):
        check(len(bytes.fromhex(files[name])), 32, name)
    if files["before"] == files["after"]:
        raise ValueError("expected different Spider builds")
    for rows, expected in [(report["preflight"], [(0, jobs, case) for jobs in JOBS for case in CASES]),
                           (report["trials"], list(schedule()))]:
        check([(r["pair"], r["jobs"], r["case"]) for r in rows], expected, "trial order")
        for row in rows:
            validate(row, report["origin"], PAGES)
    check(report["summary"], summarize(report["trials"]), "summary")


def run(args):
    binaries = {name: getattr(args, name).resolve(strict=True) for name in (*CASES, "pool")}
    files = {k: digest(p) for k, p in binaries.items()}
    if files["before"] == files["after"]:
        raise ValueError("supply two different Spider builds")
    pages = 32 if args.smoke else PAGES
    versions = {k: subprocess.check_output([binaries[k], "--version"], text=True, timeout=10).strip()
                for k in CASES}
    with tls_server(TimedOrigin) as site:
        instrument(site)

        def sample(pair, jobs, case):
            with tempfile.TemporaryDirectory() as directory:
                row = trial(site, binaries[case], binaries["pool"], directory, pages, jobs, case, pair)
            print(json.dumps(row), file=sys.stderr, flush=True)
            return row

        preflight = [sample(0, jobs, case) for jobs in JOBS for case in CASES]
        initial = throttles()
        trials = [sample(*entry) for entry in schedule() if not args.smoke or entry[0] == 1]
        final = throttles()
        if args.smoke:
            return
        report = dict(config=config(), origin=site.url, binaries_sha256=files,
                      versions=versions, host=host_info(),
                      quota_hits=final - initial if None not in (final, initial) else None,
                      preflight=preflight, trials=trials, summary=summarize(trials))
    check({k: digest(p) for k, p in binaries.items()}, files, "executables changed during run")
    verify(report)
    with args.run.open("x") as out:
        json.dump(report, out, indent=2)
        out.write("\n")
    print(json.dumps(report["summary"], indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--smoke", action="store_true")
    action.add_argument("--run", type=Path, metavar="REPORT")
    action.add_argument("--verify", type=Path, metavar="REPORT")
    for name in (*CASES, "pool"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    if args.verify:
        raw = args.verify.read_bytes()
        report = json.loads(raw)
        verify(report, sha256(raw).hexdigest())
        print(json.dumps(report["summary"], indent=2))
    else:
        if not all((args.before, args.after, args.pool)):
            parser.error("supply --before, --after, and --pool")
        if args.run and args.run.exists():
            parser.error("choose a new report path")
        run(args)


if __name__ == "__main__":
    main()
