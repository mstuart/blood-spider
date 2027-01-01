#!/usr/bin/env python3
"""Compare two local SQLite frontier workers with identical HTTPS reuse."""

import argparse
from contextlib import closing
from hashlib import sha256
import inspect
import json
from pathlib import Path
import re
import shutil
import sqlite3
from statistics import median
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.frontier_https import run as fixture
from pool import test as pool

CASES, JOBS, PAGES = fixture.CASES, fixture.JOBS, fixture.PAGES
check = fixture.check
CLOCK = Path(__file__).with_name("clock.py").resolve()
COUNTERS = ("wall_ns", "user_us", "system_us", "rss_kib", "launcher_kib")


def config():
    # Pool protocol tests contain release-specific User-Agent assertions.
    # Pin only the definitions that supply this loopback fixture.
    parts = (pool.Server, pool.Fixture, pool.certificate, pool.tls_server,
             pool.environment, fixture.Origin)
    sources = {path: fixture.digest(ROOT / path) for path in (
        "benchmarks/frontier_store/run.py", "benchmarks/frontier_store/clock.py",
        "benchmarks/frontier_https/run.py")}
    sources["tls_fixture"] = sha256("".join(map(inspect.getsource, parts)).encode()).hexdigest()
    return dict(pages=PAGES, jobs=list(JOBS), pairs=fixture.PAIRS, seed=fixture.SEED,
                work_options=fixture.OPTIONS, sources=sources)


def journal(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        check(db.execute("PRAGMA journal_mode").fetchone(), ("wal",), "journal mode")


def storage_counts(trace, db):
    # strace -yy labels the descriptor with the path at the time of the call.
    counts = {str(db): 0, str(db) + "-wal": 0}
    opens = 0
    for line in trace.splitlines():
        if line.startswith("openat("):
            if "O_RDWR" in line and line.endswith(f"<{db}>"):
                opens += 1
            continue
        match = re.fullmatch(r"(?:fdatasync|fsync)\(\d+<(.+)>\)\s+= 0", line)
        if not match:
            raise ValueError(f"unexpected or failed sync: {line[:200]}")
        path = match[1]
        if path in counts:
            counts[path] += 1
    return dict(db_opens=opens, db_syncs=counts[str(db)], wal_syncs=counts[str(db) + "-wal"])


def trial(site, binary, helper, root, pages, jobs, case, pair, strace):
    db = root / "queue" / "frontier.db"
    starts, trace = root / "starts", root / "syncs"
    env = fixture.environment(HOME=str(root), PATH=str(root), CURL_CA_BUNDLE=site.ca,
                              HELPER=str(helper), STARTS=str(starts))
    if not pair:
        helper = root / "count"
        helper.write_text('#!/bin/sh\necho "$$" >> "$STARTS" || exit 1\nexec "$HELPER"\n')
        helper.chmod(0o700)

    row = dict(pair=pair, jobs=jobs, case=case)

    def cli(action, *args, data=b""):
        cmd = [binary, "frontier", action, "queue", *args]
        if action == "work":
            if pair:
                cmd = [sys.executable, "-IBS", CLOCK, *cmd]
            else:
                cmd = [strace, "-qq", "-yy", "-e", "signal=none", "-e", "trace=openat,fsync,fdatasync",
                       "-o", trace, *cmd]
        proc = subprocess.run(cmd, cwd=root, env=env, input=data, capture_output=True, timeout=130)
        if proc.returncode:
            raise RuntimeError(f"{case} {action} exited {proc.returncode}: {proc.stderr[:500]!r}")
        if action == "work" and pair:
            row.update(zip(COUNTERS, map(int, proc.stderr.split()), strict=True))
        else:
            check(proc.stderr, b"", action + " stderr")
        return proc.stdout

    seeds = "".join(site.url + p + "\n" for p in fixture.paths(pages)).encode()
    check(json.loads(cli("enqueue", data=seeds)), dict(submitted=pages), "submitted")
    check(json.loads(cli("status")), dict(pending=pages, succeeded=0, failed=0, leased=0), "initial queue")
    journal(db)
    with site.lock:
        site.requests.clear()
        site.accepts = 0

    output = cli("work", "--jobs", str(jobs), "--limit", str(pages), "--https-pool", helper,
                 *fixture.OPTIONS)
    check(json.loads(output), dict(processed=pages, failed=0), "work")
    with site.lock:
        row["tls_accepts"] = site.accepts
        span = fixture.check_requests(site.requests, pages, jobs)
    if pair:
        row["robots_to_last_get_ns"] = span
    else:
        row["helper_starts"] = len(starts.read_text().splitlines())
        row.update(storage_counts(trace.read_text(), db))
    journal(db)
    fixture.check_database(db, site.url, pages, jobs)
    check(json.loads(cli("status")), dict(pending=0, succeeded=pages, failed=0, leased=0), "final queue")
    exported = cli("export")
    check(exported, b"".join(fixture.expected_export(site.url, pages)), "export bytes")
    row.update(journal="wal", robots=pages // jobs, succeeded=pages,
               export_sha256=sha256(exported).hexdigest())
    validate(row, site.url, pages)
    return row


def validate(row, origin, pages):
    fields = ((*COUNTERS, "robots_to_last_get_ns") if row["pair"] else
              ("helper_starts", "db_opens", "wal_syncs", "db_syncs"))
    for key in ("pair", "jobs", "tls_accepts", "robots", "succeeded", *fields):
        if type(row[key]) is not int:
            raise ValueError(f"expected an integer for {key}")
    jobs = row["jobs"]
    leases = pages // jobs
    check(row["journal"], "wal", "journal mode")
    check(row["robots"], leases, "robots")
    check(row["succeeded"], pages, "pages")
    check(row["tls_accepts"], jobs, "reused TLS connections")
    check(row["export_sha256"], sha256(b"".join(fixture.expected_export(origin, pages))).hexdigest(),
          "export digest")
    if not row["pair"]:
        check(row["helper_starts"], 1, "helper starts")
        if row["db_opens"] < 1:
            raise ValueError("missing writable database open")
        # One durable claim and one durable completion per lease. Extra syncs
        # can occur at WAL creation and checkpoint. Do not pin their count.
        if row["wal_syncs"] < 2 * leases or row["db_syncs"] < 1:
            raise ValueError(f"too few syncs for {leases} leases: {row}")
    elif not (0 < row["robots_to_last_get_ns"] < row["wall_ns"]
              and min(row["user_us"], row["system_us"]) >= 0
              and row["user_us"] + row["system_us"] > 0
              and min(row["rss_kib"], row["launcher_kib"]) > 0):
        raise ValueError("invalid work measurements")


def summarize(rows):
    summary = fixture.summarize(rows)
    for jobs in JOBS:
        old, new = ([r["rss_kib"] for r in rows if r["jobs"] == jobs and r["case"] == case]
                    for case in CASES)
        ratios = [a / b for a, b in zip(old, new, strict=True)]
        summary[str(jobs)]["rss_kib"] = dict(before=median(old), after=median(new),
                                             paired_before_over_after=round(median(ratios), 4),
                                             after_wins=sum(x > 1 for x in ratios))
    return summary


def preflights():
    return [(0, jobs, case) for jobs in JOBS for case in CASES]


def verify(report):
    check(report["config"], config(), "protocol")
    origin = re.fullmatch(r"https://127\.0\.0\.1:(\d{1,5})", report["origin"])
    if not origin or not 1 <= int(origin[1]) <= 65535:
        raise ValueError("expected a loopback HTTPS origin")
    for case in CASES:
        if not report["versions"][case].strip():
            raise ValueError(f"missing {case} version")
    if report["quota_hits"] is not None and report["quota_hits"] < 0:
        raise ValueError("invalid throttling count")
    files = report["binaries_sha256"]
    for name in (*CASES, "pool"):
        if not re.fullmatch("[0-9a-f]{64}", files[name]):
            raise ValueError(f"invalid {name} digest")
    if files["before"] == files["after"]:
        raise ValueError("expected different Spider builds")
    for rows, expected in [(report["preflight"], preflights()), (report["trials"], list(fixture.schedule()))]:
        check([(r["pair"], r["jobs"], r["case"]) for r in rows], expected, "trial order")
        for row in rows:
            validate(row, report["origin"], PAGES)
    check(report["summary"], summarize(report["trials"]), "summary")


def run(args):
    strace = shutil.which("strace")
    if not strace or sys.platform != "linux":
        raise SystemExit("run the comparison on Linux with strace installed")
    binaries = {name: getattr(args, name).resolve(strict=True) for name in (*CASES, "pool")}
    files = {name: fixture.digest(path) for name, path in binaries.items()}
    if not args.smoke and files["before"] == files["after"]:
        raise ValueError("supply different Spider builds for a full comparison")
    pages = 32 if args.smoke else PAGES
    versions = {k: subprocess.check_output([binaries[k], "--version"], text=True, timeout=10).strip()
                for k in CASES}
    with fixture.tls_server(fixture.TimedOrigin) as site:
        fixture.instrument(site)

        def sample(pair, jobs, case):
            with tempfile.TemporaryDirectory() as directory:
                row = trial(site, binaries[case], binaries["pool"], Path(directory).resolve(),
                            pages, jobs, case, pair, strace)
            print(json.dumps(row), file=sys.stderr, flush=True)
            return row

        preflight = [sample(*entry) for entry in preflights()]
        initial = fixture.throttles()
        trials = [sample(*entry) for entry in fixture.schedule() if not args.smoke or entry[0] == 1]
        final = fixture.throttles()
        if args.smoke:
            return
        report = dict(config=config(), origin=site.url, binaries_sha256=files, versions=versions,
                      host=fixture.host_info(), quota_hits=final - initial if None not in (final, initial) else None,
                      preflight=preflight, trials=trials, summary=summarize(trials))
    check({k: fixture.digest(p) for k, p in binaries.items()}, files, "executables changed during run")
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
        report = json.loads(args.verify.read_text())
        verify(report)
        print(json.dumps(report["summary"], indent=2))
    else:
        if not all((args.before, args.after, args.pool)):
            parser.error("supply --before, --after, and --pool")
        if args.run and args.run.exists():
            parser.error("choose a new report path")
        run(args)


if __name__ == "__main__":
    main()
