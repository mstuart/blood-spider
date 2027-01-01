"""Compare repaired selector batches on trusted Spider CLIs in groups of three, or verify a report."""

import argparse
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from literal import unique_keys
import sections

BUILDS = ("0.56.0", "0.57.0", "0.58.0")
NEXT = ("0.57.0", "0.58.0", "0.59.0")
FRAMES = 48
# Each build runs twice in each position and precedes each other build three times.
def orders(versions):
    return [order[i:] + order[:i] for order in (versions, versions[::-1]) for i in range(3)]


ORDERS = orders(BUILDS)
SELECTORS = dict(zip(sections.ENGINES, sections.DIRECT, strict=True))
EXPECTED = [list(map(str, range(sections.LARGE_ROWS)))] * FRAMES


def digest(data):
    return sha256(sections.encoded(data)).hexdigest()


def pages():
    # A plain title forces the full scan without changing the selected tree on any build.
    closed = sections.large_table(True)
    return {"omitted": sections.large_table(False), "explicit": closed,
            "title": "<title>Prices</title>" + closed}


def protocol(versions=BUILDS):
    inputs = {name: dict(bytes=len(page.encode()), sha256=sha256(page.encode()).hexdigest())
              for name, page in pages().items()}
    return dict(pages=inputs, selectors=SELECTORS, flag="--repair-html", rows=sections.LARGE_ROWS,
                warmup_batches=1, frames_per_batch=FRAMES, timed_orders=orders(versions))


def child_cpu_us():
    import resource

    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round((usage.ru_utime + usage.ru_stime) * 1_000_000)


def sample(binary, engine, frames):
    # The harness waits for exactly one child here. sections.batch times process
    # startup through exit and stops the wall clock before Python decodes JSON.
    before = child_cpu_us()
    replies, wall = sections.batch(binary, "repaired", engine, SELECTORS[engine], frames, timed=True)
    cpu = child_cpu_us() - before
    if replies != EXPECTED:
        raise ValueError(f"{binary} {engine}: expected {FRAMES} ordered replies of {sections.LARGE_ROWS} prices")
    return dict(wall_ns=wall, cpu_us=cpu, replies_sha256=digest(replies))


def stats(rounds, metric, units_per_ms, versions):
    values = {b: [r[b][metric] for r in rounds] for b in versions}
    paired = {}
    for a, b in combinations(versions, 2):
        changes = [(y / x - 1) * 100 for x, y in zip(values[a], values[b], strict=True)]
        paired[f"{a}->{b}"] = dict(median_change_pct=round(median(changes), 2),
                                    faster_pairs=sum(n < 0 for n in changes))
    return dict(median_ms_per_page={b: round(median(v) / units_per_ms / FRAMES, 5)
                                    for b, v in values.items()}, paired=paired)


def summary(results, versions=BUILDS):
    if set(results) != {f"{name}.{engine}" for name in pages() for engine in SELECTORS}:
        raise ValueError("wrong workload set")
    expected = digest(EXPECTED)
    scores = {}
    for key, rounds in results.items():
        if not isinstance(rounds, list) or len(rounds) != len(ORDERS):
            raise ValueError("wrong round count")
        for run in rounds:
            if set(run) != set(versions):
                raise ValueError("wrong paired builds")
            for entry in run.values():
                if set(entry) != {"wall_ns", "cpu_us", "replies_sha256"} or entry["replies_sha256"] != expected:
                    raise ValueError("wrong batch replies")
                if any(type(entry[k]) is not int or entry[k] <= 0 for k in ("wall_ns", "cpu_us")):
                    raise ValueError("invalid timing")
        scores[key] = dict(wall=stats(rounds, "wall_ns", 1_000_000, versions), cpu=stats(rounds, "cpu_us", 1000, versions))
    return scores


def verify(report):
    fields = ("builds", "protocol", "results")
    if set(report) != {*fields, "sha256", "summary"}:
        raise ValueError("wrong report fields")
    versions = tuple(sorted(report["builds"]))
    if sections.encoded(report["protocol"]) != sections.encoded(protocol(versions)):
        raise ValueError("wrong protocol")
    if versions not in (BUILDS, NEXT):
        raise ValueError("wrong build set")
    for version, info in report["builds"].items():
        if (set(info) != {"version", "sha256"} or info["version"] != f"spider {version}"
                or not re.fullmatch("[a-f0-9]{64}", info["sha256"])):
            raise ValueError("invalid build identity")
    if report["sha256"] != digest({key: report[key] for key in fields}):
        raise ValueError("source data changed")
    if sections.encoded(report["summary"]) != sections.encoded(summary(report["results"], versions)):
        raise ValueError("summary disagrees with samples")


def measure(binaries):
    versions = tuple(binaries)
    if versions not in (BUILDS, NEXT):
        raise ValueError("unexpected release group")
    builds = {}
    for version, binary in binaries.items():
        label = subprocess.check_output([binary, "--version"], timeout=10).decode().strip()
        if label != f"spider {version}":
            raise ValueError(f"{binary}: expected spider {version}, got {label}")
        builds[version] = dict(version=label, sha256=sha256(binary.read_bytes()).hexdigest())
    results = {}
    for name, page in pages().items():
        frames = (sections.encoded(page) + b"\n") * FRAMES
        for engine in SELECTORS:
            for b in versions:
                sample(binaries[b], engine, frames)  # Check warm-up replies too.
            results[f"{name}.{engine}"] = [
                {b: sample(binaries[b], engine, frames) for b in order} for order in orders(versions)
            ]
    sections.check_binaries(binaries, builds)
    report = dict(builds=builds, protocol=protocol(versions), results=results)
    report["sha256"] = digest(report)
    report["summary"] = summary(results, versions)
    verify(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binaries", type=Path, nargs="*")
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--through", choices=("0.58", "0.59"), help="last build to measure (default 0.58)")
    args = parser.parse_args()
    if args.verify and args.through:
        parser.error("--through applies only to measurement")
    versions = NEXT if args.through == "0.59" else BUILDS
    if args.verify and not args.binaries:
        verify(json.loads(args.verify.read_bytes(), object_pairs_hook=unique_keys))
        print("Verified batch inputs, reply digests, paired samples and timing summaries")
    elif not args.verify and len(args.binaries) == len(BUILDS):
        binaries = {v: p.resolve(strict=True) for v, p in zip(versions, args.binaries, strict=True)}
        print(sections.encoded(measure(binaries)).decode())
    else:
        parser.error("provide three consecutive binaries in order, or --verify PATH")


if __name__ == "__main__":
    main()
