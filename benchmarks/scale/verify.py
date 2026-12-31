"""Check the four archived frontier reports offline without running Spider."""

import argparse
import json
from pathlib import Path
import re
from statistics import median


HERE = Path(__file__).resolve().parent
VERSIONS = {"old": "spider 0.12.0", "current": "spider 0.13.0"}
TIMINGS = ("duplicate", "empty_claim", "completed_status", "pending_status")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "duplicate JSON key")
    return result


def invalid_number(value):
    raise ValueError(f"invalid JSON number {value}")


def expect(record, **fields):
    for key, value in fields.items():
        check(type(record[key]) is type(value) and record[key] == value, f"expected {key} = {value}")


def positive(record, *keys):
    for key in keys:
        check(type(record[key]) is int and record[key] > 0, f"invalid {key}")


def latency(report):
    expect(report, completed_origins=1000, pending_origins=100, pending_urls=1_000_000, rounds=7)
    builds = report["builds"]
    check(set(builds) == set(VERSIONS), "expected old and current builds")
    samples = {name: [] for name in VERSIONS}
    trials = report["trials"]
    check(len(trials) == 2 * report["rounds"], "incomplete trial pairs")
    for index, row in enumerate(trials):
        # The first build alternates each round.
        name = "old" if index % 4 in (0, 3) else "current"
        expect(row, build=name, round=index // 2 + 1,
               ready_after_duplicates=report["completed_origins"] if name == "old" else 0)
        positive(row, *(key + "_ns" for key in TIMINGS))
        samples[name].append(row)
    for name, version in VERSIONS.items():
        build = builds[name]
        expect(build, version=version)
        check(re.fullmatch("[0-9a-f]{64}", build["sha256"]), f"invalid {name} SHA-256")
        positive(build, "load_ns")
        expected = {key: median(row[key + "_ns"] for row in samples[name]) for key in TIMINGS}
        check(build["median_ns"].keys() == expected.keys(), f"wrong {name} median fields")
        expect(build["median_ns"], **expected)
    check(builds["old"]["sha256"] != builds["current"]["sha256"], "identical builds")
    return builds["current"]["sha256"]


def million(report, binary):
    expect(report, binary=binary, version=VERSIONS["current"], unique=1_000_000,
           submitted=1_100_000, leased=3 * 16)
    check(set(report["status"]) == {"pending", "leased", "failed", "succeeded"}, "wrong status fields")
    expect(report["status"], pending=report["unique"], leased=0, succeeded=0, failed=0)
    positive(report, "enqueue_ns", "status_ns", "three_claims_ns", "peak_kib", "bytes")
    expect(report, unique_per_second=round(report["unique"] * 1e9 / report["enqueue_ns"], 2))


def work(report, binary, ttl):
    expect(report, binary=binary, robots_ttl_ms=ttl, verified=1000)
    positive(report, "work_ns", "snapshots")
    check(report["snapshots"] * 50_000_000 <= report["work_ns"], "too many 50 ms polling intervals")
    expect(report, pages_per_second=round(report["verified"] * 1e9 / report["work_ns"], 2))
    workers, origins = report["workers"], report["origins"]
    check(len(workers) == len(origins) == 4, "expected four workers and four origins")
    for worker in workers:
        expect(worker, failed=0)
        check(type(worker["processed"]) is int and worker["processed"] >= 0, "invalid worker count")
    check(sum(worker["processed"] for worker in workers) == report["verified"], "wrong worker total")
    active = sum(worker["processed"] > 0 for worker in workers)
    if ttl:
        check(report["work_ns"] < ttl * 1_000_000, "run exceeds the policy lifetime")
    for site in origins:
        expect(site, pages=250)
        positive(site, "peak", "policies")
        check(site["peak"] <= 4, "exceeded the per-origin limit")
        if ttl:
            # Each process can cache all four origins for this entire short run.
            check(site["policies"] <= active, "too many cached policy requests")
        else:
            # Adaptive widths of 1, 2, 3, then 61 batches of 4 cover 250 pages.
            expect(site, policies=64)
    if ttl:
        minimum = sum((worker["processed"] + 249) // 250 for worker in workers)
        check(sum(site["policies"] for site in origins) >= minimum, "too few policy requests")


def verify(directory):
    def read(name, validate, *args):
        try:
            data = json.loads((directory / name).read_text(encoding="utf-8"),
                              object_pairs_hook=unique_object, parse_constant=invalid_number)
            return validate(data, *args)
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise ValueError(f"{name}: {error}") from error

    binary = read("latency.json", latency)
    read("million.json", million, binary)
    for ttl in (0, 60_000):
        read(f"work-{ttl}.json", work, binary, ttl)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=HERE)
    try:
        verify(parser.parse_args().directory)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Invalid frontier archive. {error}\n")
    print("Verified frontier latency, million-URL import, and both four-worker runs")
