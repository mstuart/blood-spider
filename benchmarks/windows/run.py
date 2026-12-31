#!/usr/bin/env python3
"""Compare fixed batches and request windows in complete local HTTP and HTTPS crawls."""

import argparse
from hashlib import sha256
from itertools import permutations, product
import json
from pathlib import Path
import platform
from random import Random
import re
from statistics import median
import subprocess
import sys
from time import sleep

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.window import Pages, origin, trial


CHILDREN, JOBS, WINDOW = 64, 4, 16
CASES = ("baseline", "fixed", "window")
WORKLOADS = tuple(product(("http", "https"), ("constant", "mixed")))
VERSIONS = {"baseline": "spider 0.12.0", "spider": "spider 0.13.0"}
SOURCES = {"driver": Path(__file__), "fixture": ROOT / "scripts/window.py", "server": ROOT / "pool/test.py"}


def station(number):
    """A departure board with one station number, navigation, and a variable-length table."""
    routes = ("Fern Park", "City Hall", "Quay &amp; Market", "Union Square", "Museum", "North Point")
    rows = []
    for i in range(8 + number % 9):
        minutes = 480 + 7 * i + number
        rows.append(
            f'<tr data-service="{number}-{i}"><td><a href="/routes/{i + 1}">{routes[i % len(routes)]}</a></td>'
            f'<td><time>{minutes // 60:02d}:{minutes % 60:02d}</time></td><td>{1 + i % 4}</td></tr>'
        )
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Station {number}</title></head>'
        '<body><nav><a href="/">Stations</a><a href="/fares">Tickets</a></nav><main>'
        f'<header><p>Station number</p><h1>{number}</h1></header><h2>Weekday departures</h2>'
        '<table><thead><tr><th>Destination</th><th>Departure</th><th>Platform</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></main><footer>All times are local.</footer></body></html>'
    ).encode()


class Stations(Pages):
    def respond(self, site, path):
        if path in ("/robots.txt", "/"):
            return super().respond(site, path)
        body = site.documents[path]
        with site.lock:
            site.active += 1
            site.peak = max(site.peak, site.active)
        sleep(site.delays[int(path[1:]) - 1])
        with site.lock:
            site.active -= 1
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run_case(site, binary, pool, width, delays):
    sample = trial(site, binary, pool, [ms / 1000 for ms in delays], jobs=JOBS, window=width)
    if [path for path, *_ in site.clients[:2]] != ["/robots.txt", "/"]:
        raise ValueError("expected robots before the index")
    sample["connections"] = len({peer for _, peer, _ in site.clients})
    if sample["connections"] != JOBS:
        raise ValueError(f"expected {JOBS} reused sockets, got {sample['connections']}")
    sample["pages_per_s"] = sample["verified"] * 1e9 / sample["ns"]
    return sample


def schedule():
    # The first group is a discarded warmup. Each workload then uses all
    # six case orders, with identical delays for each member of a group.
    rng = Random(130)
    orders = list(permutations(CASES))
    for index in range(-1, len(orders)):
        mixed = [1, 1, 1, 21] * (CHILDREN // 4)
        rng.shuffle(mixed)
        order = []
        for offset in range(len(WORKLOADS)):
            group = (index + offset) % len(WORKLOADS)
            for case in orders[(index + group) % len(orders)]:
                order.append((*WORKLOADS[group], case))
        yield {"constant": [6] * CHILDREN, "mixed": mixed}, order


def measure(programs, documents):
    rounds = []
    with origin(False) as http, origin(True) as https:
        http.RequestHandlerClass = https.RequestHandlerClass = Stations
        http.documents = https.documents = documents
        sites = {"http": http, "https": https}
        for index, (delays, order) in enumerate(schedule()):
            samples = []
            for scheme, profile, case in order:
                binary, helper, width = programs[case]
                pool = helper if scheme == "https" else None
                result = run_case(sites[scheme], binary, pool, width, delays[profile])
                samples.append({"scheme": scheme, "profile": profile, "case": case, **result})
            if index:
                rounds.append({"delays_ms": delays, "samples": samples})
    return rounds


def summarize(rounds):
    summary = {}
    for scheme, profile in WORKLOADS:
        paired = [
            {s["case"]: s for s in row["samples"] if s["scheme"] == scheme and s["profile"] == profile}
            for row in rounds
        ]
        stats = {}
        for case in CASES:
            stats[case] = {
                "median_ms": median(pair[case]["ns"] for pair in paired) / 1e6,
                "median_pages_per_s": median(pair[case]["pages_per_s"] for pair in paired),
            }
        stats["window_faster_than"] = {
            case: sum(pair["window"]["ns"] < pair[case]["ns"] for pair in paired)
            for case in ("baseline", "fixed")
        }
        summary[f"{scheme}_{profile}"] = stats
    return summary


def check_header(data, pages, keys):
    if (data["jobs"], data["window"], data["pages"]) != (JOBS, WINDOW, pages):
        raise ValueError("unexpected workload size")
    hashes = data["sha256"]
    if set(hashes) != set(keys) or not all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values()):
        raise ValueError("missing or malformed SHA-256")
    for row in data["rounds"]:
        if any(type(s["ns"]) is not int or s["ns"] <= 0 for s in row["samples"]):
            raise ValueError("expected positive durations in nanoseconds")


def verify_cli(data, documents, historical=False):
    check_header(data, CHILDREN + 1, ["baseline", "baseline_pool", "spider", "pool", *SOURCES])
    # The 0.13 archive fingerprints the original driver and helper tests.
    # New trials must fingerprint the exact local files that produced them.
    if not historical:
        for name, path in SOURCES.items():
            if sha256(path.read_bytes()).hexdigest() != data["sha256"][name]:
                raise ValueError(f"{name} source changed")
    if data["versions"] != VERSIONS or data["child_bytes"] != sum(map(len, documents.values())):
        raise ValueError("unexpected versions or fixture size")
    rounds = data["rounds"]
    for row, (delays, order) in zip(rounds, list(schedule())[1:], strict=True):
        samples = row["samples"]
        if row["delays_ms"] != delays or [(s["scheme"], s["profile"], s["case"]) for s in samples] != order:
            raise ValueError("CLI order or delays changed")
        for s in samples:
            if (s["verified"], s["requests"], s["connections"]) != (CHILDREN + 1, CHILDREN + 2, JOBS):
                raise ValueError("incorrect row, request, or connection count")
            if not 1 <= s["peak"] <= JOBS or s["pages_per_s"] != s["verified"] * 1e9 / s["ns"]:
                raise ValueError("incorrect peak or throughput")
    if data["summary"] != summarize(rounds):
        raise ValueError("CLI summary does not match the samples")


def verify_pool(data):
    check_header(data, CHILDREN, CASES)
    if data["sha256"]["fixed"] != data["sha256"]["window"]:
        raise ValueError("fixed and window helpers differ")
    # The direct helper driver shuffles both slow URLs and case order.
    rng = Random(130)
    rounds = data["rounds"]
    if len(rounds) != 9:
        raise ValueError("expected nine measured pool rounds")
    for row in [None, *rounds]:
        mixed = [1, 1, 1, 21] * (CHILDREN // 4)
        rng.shuffle(mixed)
        delays = {"uniform": [6] * CHILDREN, "mixed": mixed}
        order = list(product(delays, ("fixed", "window", "baseline")))
        rng.shuffle(order)
        if row is None:
            continue
        if row["delays_ms"] != delays or [(s["work"], s["case"]) for s in row["samples"]] != order:
            raise ValueError("pool order or delays changed")
    medians = {
        work: {case: median(s["ns"] for row in rounds for s in row["samples"]
                            if s["case"] == case and s["work"] == work) / 1e6 for case in CASES}
        for work in ("uniform", "mixed")
    }
    if medians != data["median_ms"]:
        raise ValueError("pool medians do not match the samples")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", nargs="?", const=Path(__file__).with_name("results.json"), type=Path,
                        help="Check the CLI archive and the adjacent benchmark's pool.json")
    flags = ("baseline", "baseline-pool", "spider", "pool")
    for flag in flags:
        parser.add_argument("--" + flag, type=Path)
    args = parser.parse_args()
    documents = {f"/{n}": station(n) for n in range(1, CHILDREN + 1)}
    if args.verify:
        raw = args.verify.read_bytes()
        historical = sha256(raw).hexdigest() == "f770538bb837a45198637a36d5b3b4e8e51842a32653f51add16bb5fecbfe965"
        if args.verify.resolve() == Path(__file__).with_name("results.json").resolve() and not historical:
            raise ValueError("published 0.13 samples changed")
        verify_cli(json.loads(raw), documents, historical)
        verify_pool(json.loads(Path(__file__).with_name("pool.json").read_text()))
        print("Verified 72 CLI samples and 54 HTTPS helper samples")
        return
    if not __debug__:
        parser.error("run without -O so the CLI fixture validates its results")
    binaries = {}
    for flag in flags:
        key = flag.replace("-", "_")
        path = getattr(args, key)
        if not path:
            parser.error(f"missing --{flag}")
        binaries[key] = path.resolve(strict=True)
    programs = {
        "baseline": (binaries["baseline"], binaries["baseline_pool"], 0),
        "fixed": (binaries["spider"], binaries["pool"], 0),
        "window": (binaries["spider"], binaries["pool"], WINDOW),
    }
    versions = {
        name: subprocess.check_output([binaries[name], "--version"], timeout=10, text=True).strip()
        for name in ("baseline", "spider")
    }
    if versions != VERSIONS:
        parser.error(f"expected Spider 0.12.0 and 0.13.0, got {versions}")

    files = {**binaries, **SOURCES}
    hashes = {name: sha256(path.read_bytes()).hexdigest() for name, path in files.items()}
    rounds = measure(programs, documents)
    for name, path in files.items():
        if sha256(path.read_bytes()).hexdigest() != hashes[name]:
            raise ValueError(f"{name} changed during the run")
    print(json.dumps({
        "versions": versions, "python": platform.python_version(), "system": platform.system(),
        "machine": platform.machine(), "sha256": hashes, "jobs": JOBS, "window": WINDOW,
        "pages": CHILDREN + 1, "child_bytes": sum(map(len, documents.values())),
        "summary": summarize(rounds), "rounds": rounds,
    }, indent=2))


if __name__ == "__main__":
    main()
