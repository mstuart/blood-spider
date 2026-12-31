"""Compare two Spider builds on fresh queues or check archived import timings offline."""

import argparse
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
from statistics import median
import subprocess
import tempfile
import time


HERE = Path(__file__).resolve().parent
# Paired rounds, then (URL count, distinct origin count) for each workload.
FRESH = (7, [(50_000, 100), (10_000, 10_000)])
CASES = {"fresh": FRESH, "million": (2, [(1_000_000, 100)]), "repeat-fresh": FRESH}
BUILDS = ("old", "new")


def check(condition, error):
    if not condition:
        raise ValueError(error)


def sample(binary, source, count, origins):
    import resource

    def child_cpu():
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        return usage.ru_utime + usage.ru_stime

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "queue"
        with source.open("rb") as seeds:
            before = child_cpu()
            start = time.perf_counter_ns()
            output = subprocess.check_output([binary, "frontier", "enqueue", folder], stdin=seeds, timeout=450)
            elapsed = time.perf_counter_ns() - start
            cpu = child_cpu() - before
        check(json.loads(output) == {"submitted": count}, "wrong submission count")
        status = json.loads(subprocess.check_output([binary, "frontier", "status", folder], timeout=60))
        check(status == dict(pending=count, succeeded=0, failed=0, leased=0), "incorrect status")
        uri = (folder / "frontier.db").resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            check(db.execute("SELECT count(*) FROM queue").fetchone() == (count,), "wrong queue size")
            ready = db.execute("SELECT count(*) FROM origins WHERE ready=1").fetchone()
            check(ready == (origins,), "wrong number of ready origins")
            counts = db.execute("SELECT pending,succeeded,failed FROM frontier_counts").fetchall()
            check(counts == [(count, 0, 0)], "incorrect stored counters")
            check(db.execute("PRAGMA quick_check").fetchall() == [("ok",)], "SQLite quick_check failed")
    return dict(ms=round(elapsed / 1e6, 3), cpu_ms=round(cpu * 1000, 3))


def medians(samples):
    return {name: median(row["ms"] for row in samples[name]) for name in BUILDS}


def measure(case, binaries):
    rounds, workloads = CASES[case]
    digests = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in binaries.items()}
    check(digests["old"] != digests["new"], "choose two different builds")
    tests = {}
    for count, origins in workloads:
        samples = {name: [] for name in BUILDS}
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "seeds"
            with source.open("w", encoding="ascii") as seeds:
                for i in range(count):
                    seeds.write(f"https://s{i % origins}.invalid/p/{i}\n")
            for index in range(rounds):
                for name in (BUILDS if index % 2 == 0 else reversed(BUILDS)):
                    samples[name].append(sample(binaries[name], source, count, origins))
        tests[f"{count}/{origins}"] = dict(samples=samples, median=medians(samples))
    return dict(rounds=rounds, sha256=digests, tests=tests)


def unique_object(pairs):
    data = dict(pairs)
    check(len(data) == len(pairs), "duplicate JSON field")
    return data


def verify_case(case, report):
    rounds, workloads = CASES[case]
    check(set(report) == {"rounds", "sha256", "tests"}, "wrong report fields")
    check(type(report["rounds"]) is int and report["rounds"] == rounds, "wrong number of rounds")
    hashes = report["sha256"]
    check(set(hashes) == set(BUILDS) and hashes["old"] != hashes["new"], "expected two distinct builds")
    for name in BUILDS:
        check(re.fullmatch("[0-9a-f]{64}", hashes[name]), f"invalid {name} SHA-256")
    tests = report["tests"]
    check(set(tests) == {f"{n}/{k}" for n, k in workloads}, "wrong import workloads")
    for label, test in tests.items():
        check(set(test) == {"samples", "median"}, f"{label} has unexpected fields")
        samples = test["samples"]
        check(set(samples) == set(BUILDS), f"{label} needs both builds")
        for name, rows in samples.items():
            check(isinstance(rows, list) and len(rows) == rounds, f"{label} {name} missing samples")
            for row in rows:
                check(set(row) == {"ms", "cpu_ms"}, f"{label} {name} wrong timing fields")
                for key, value in row.items():
                    check(type(value) in (int, float) and math.isfinite(value) and value > 0,
                          f"{label} {name} invalid {key}")
        check(test["median"] == medians(samples), f"{label} medians differ from samples")
    return hashes


def verify(directory):
    expected = None
    for case in CASES:
        path = directory / f"{case}.json"
        try:
            report = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
            hashes = verify_case(case, report)
            check(expected is None or expected == hashes, "binary digests changed between reports")
            expected = hashes
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as error:
            raise ValueError(f"{path.name}: {error}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--case", choices=CASES)
    parser.add_argument("--directory", type=Path, help="directory of reports for --verify")
    parser.add_argument("--baseline", type=Path, help="trusted Spider 0.13 binary")
    parser.add_argument("--spider", type=Path, help="trusted development binary")
    args = parser.parse_args()
    try:
        if args.verify:
            verify(args.directory or HERE)
            print("Verified paired frontier import timings for three workloads")
        else:
            if not args.baseline or not args.spider or args.directory:
                parser.error("--case requires --baseline and --spider. Use --directory with --verify only.")
            report = measure(args.case, {"old": args.baseline.resolve(strict=True),
                                         "new": args.spider.resolve(strict=True)})
            verify_case(args.case, report)
            print(json.dumps(report, indent=2))
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"Frontier import check failed. {error}\n")


if __name__ == "__main__":
    main()
