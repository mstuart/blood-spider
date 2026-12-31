"""Compare fixed and rolling HTTP on a single binary, with and without /proc sampling."""

import argparse
import itertools
import json
import os
import platform
import re
import signal
import subprocess
import sys
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / name) for name in ("rolling_buffer", "window_tail")]
import compare as reference
import driver as tail
from measure import (
    JOBS,
    WORKS,
    command,
    documents,
    fingerprint,
    hashes,
    memory,
    network,
    origin,
    require,
)

TIMER = HERE / "clock_child.py"
BLOCKS = ("plain", "monitored")
CASES = ("fixed", "rolling")
DELAYED = ("uniform", "sparse")
PROFILES = {**WORKS, **dict.fromkeys(DELAYED, (tail.CHILDREN + 1, 0))}
ROUNDS = 8


def config():
    sources = reference.config()["sources"]
    sources.update(
        hashes({"schedule": Path(__file__), "clock": TIMER, "delay": Path(tail.__file__)})
    )
    return {
        "sources": sources,
        "rounds": ROUNDS,
        "jobs": JOBS,
        "window": 16,
        "retries": 0,
        "delay_ms": 0,
        "sample_ms": reference.m.watch.INTERVAL_MS,
        "rescan_ms": reference.m.watch.RESCAN_MS,
    }


def order(i):
    # All eight arrangements of two adjacent pairs and their two internal orders.
    i = (0, 7, 3, 4, 6, 1, 5, 2)[i]
    for block in BLOCKS[::-1] if i & 1 else BLOCKS:
        reverse = i & (2 if block == "plain" else 4)
        for case in CASES[::-1] if reverse else CASES:
            yield block, case


class Arrivals(list):
    def append(self, event):
        super().append((event[0], event[1], perf_counter_ns()))


@contextmanager
def server(profile):
    pages = documents(*PROFILES[profile])
    if profile in DELAYED:
        with network.origin("http", None) as site:
            site.RequestHandlerClass = tail.Timed
            site.pages = pages
            site.wires = tail.responses(pages)
            yield site
    else:
        with origin("http", None, pages) as site:
            yield site


def invoke(cmd, env):
    with subprocess.Popen(
        cmd,
        env=env,
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as proc:
        try:
            raw, stderr = proc.communicate(timeout=25)
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            raise
        require(proc.returncode == 0, f"timing failed: {stderr[:500]!r}")
    return json.loads(raw)


def trial(site, profile, i, block, case, spider, env):
    site.clients = Arrivals()
    if profile in DELAYED:
        with site.lock:
            site.wait = dict(zip(list(site.pages)[1:], tail.delays(i, profile), strict=True))
            site.peak, site.spans = 0, {}
    mode = "rolling" if case == "rolling" else "window16"
    cmd = command(site, mode, {"spider": spider})
    quota = tail.quota()
    stats = invoke([sys.executable, "-I", "-B", TIMER, block, *cmd], env)
    hits = None if quota is None else tail.quota() - quota
    start = stats.pop("start_ns")
    visits = [path for path, _, _ in site.clients]
    expected = [network.ROBOTS, *site.pages]
    require(
        visits[:2] == expected[:2] and Counter(visits) == Counter(expected),
        "robots or request coverage",
    )
    connections = len({peer for _, peer, _ in site.clients})
    spans = []
    if profile in DELAYED:
        with site.lock:
            require(site.active == 0 and 0 < site.peak <= JOBS, "server concurrency")
            spans = [[a - start, b - start] for a, b in (site.spans[path] for path in site.wait)]
    return dict(
        stats,
        round=i,
        block=block,
        case=case,
        requests=len(visits),
        connections=connections,
        quota_hits=hits,
        robots_ns=site.clients[0][2] - start,
        spans_ns=spans,
    )


def verify_row(row, profile, expected, i, block, case):
    count = PROFILES[profile][0]
    require((row["block"], row["case"], row["round"]) == (block, case, i), "wrong order")
    for key in (
        "rows",
        "requests",
        "connections",
        "elapsed_ns",
        "index_ns",
        "child_ns",
        "robots_ns",
        "cpu_us",
        "rss_kib",
        "voluntary",
        "involuntary",
        "round",
    ):
        require(type(row[key]) is int and row[key] >= 0, f"invalid {key}")
    require(
        (row["rows"], row["requests"], row["connections"]) == (count, count + 1, JOBS),
        "crawl counts",
    )
    require(row["output_sha256"] == expected, "wrong ordered JSONL")
    require(row["cpu_us"] > 0 and row["rss_kib"] > 0, "invalid usage")
    require(
        0 < row["robots_ns"] <= row["index_ns"] <= row["child_ns"] <= row["elapsed_ns"],
        "row clock",
    )
    hits = row["quota_hits"]
    require(hits is None or (type(hits) is int and hits >= 0), "invalid throttling")
    require(
        isinstance(row["samples"], list) and bool(row["samples"]) == (block == "monitored"),
        "sampler mode",
    )
    if block == "monitored":
        memory(row, "http")
    if profile in DELAYED:
        spans = row["spans_ns"]
        for (a, b), delay in zip(spans, tail.delays(i, profile), strict=True):
            require(
                type(a) is type(b) is int
                and row["robots_ns"] < a < b <= row["elapsed_ns"]
                and b - a >= delay * 1_000_000,
                "invalid service span",
            )
        require(row["child_ns"] >= spans[0][1], "premature child")
        require(
            max(sum(a <= t < b for a, b in spans) for t, _ in spans) <= JOBS,
            "excess concurrency",
        )
        if case == "fixed":
            require(crossed(spans) == 0, "fixed window crossed a boundary")
    else:
        require(row["spans_ns"] == [], "unexpected delayed profile")


def crossed(spans):
    return sum(
        min(a for a, _ in spans[j:]) < max(b for _, b in spans[:j])
        for j in range(16, len(spans), 16)
    )


def metrics(row):
    values = {k: row[k] for k in ("voluntary", "involuntary", "rss_kib")}
    for k in ("elapsed", "index", "child"):
        values[k + "_ms"] = row[k + "_ns"] / 1e6
    values["active_ms"] = (row["elapsed_ns"] - row["robots_ns"]) / 1e6
    values["cpu_ms"] = row["cpu_us"] / 1000
    if spans := row["spans_ns"]:
        span = max(b for _, b in spans) - min(a for a, _ in spans)
        values["service_ms"] = span / 1e6
        values["idle_fraction"] = 1 - sum(b - a for a, b in spans) / (JOBS * span)
        values["crossed"] = crossed(spans)
    if samples := row["samples"]:
        values["samples"] = len(samples)
        values["peak_pss_kib"] = max(s[1] for s in samples)
        values["max_gap_ms"] = (
            max((b[0] - a[0] for a, b in itertools.pairwise(samples)), default=0) / 1000
        )
    return values


def summary(rows):
    groups = {
        (block, case): [r for r in rows if r["block"] == block and r["case"] == case]
        for block in BLOCKS
        for case in CASES
    }
    result = {}
    for (block, case), trials in groups.items():
        values = [metrics(r) for r in trials]
        hits = [r["quota_hits"] for r in trials]
        result[block + "_" + case] = {k: round(median(v[k] for v in values), 4) for k in values[0]}
        result[block + "_" + case]["quota_hits"] = None if None in hits else sum(hits)
    for block in BLOCKS:
        pairs = list(zip(groups[block, "fixed"], groups[block, "rolling"], strict=True))
        result[block + "_rolling_faster"] = sum(b["elapsed_ns"] < a["elapsed_ns"] for a, b in pairs)
        result[block + "_rolling_over_fixed"] = round(
            median(b["elapsed_ns"] / a["elapsed_ns"] for a, b in pairs), 4
        )
    for case in CASES:
        pairs = zip(groups["plain", case], groups["monitored", case], strict=True)
        result[case + "_monitored_over_plain"] = round(
            median(b["elapsed_ns"] / a["elapsed_ns"] for a, b in pairs), 4
        )
    return result


def verify_group(profile, group):
    url = group["origin"]
    require(
        re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}", url)
        and int(url.rsplit(":", 1)[1]) <= 65535,
        "loopback only",
    )
    require(group["fixture"] == list(fingerprint(*PROFILES[profile])), "fixture drift")
    expected = reference.expected(url, PROFILES[profile][0])[0]
    plan = [(i, block, case) for i in range(ROUNDS) for block, case in order(i)]
    rows = group["rows"]
    for row, (i, block, case) in zip(rows, plan, strict=True):
        verify_row(row, profile, expected, i, block, case)
    require(summary(rows) == group["summary"], "summary drift")
    return len(rows)


def verify(data):
    require(data["config"] == config(), "changed runner or settings")
    require(set(data["groups"]) == set(PROFILES), "profile coverage")
    require(
        re.fullmatch(r"spider \d+\.\d+\.\d+", data["version"])
        and re.fullmatch("[0-9a-f]{64}", data["sha256"]),
        "build identity",
    )
    require(
        all(isinstance(data[key], str) and data[key] for key in ("linux", "machine", "python")),
        "runtime",
    )
    return sum(verify_group(profile, group) for profile, group in data["groups"].items())


def fixture_id(pages):
    # Hash the actual fixture one response at a time. Verification regenerates
    # the expected pages independently from the dimensions.
    h = sha256()
    for path, body in pages.items():
        wire = tail.responses({path: body})
        h.update(path.encode() + b"\n")
        h.update(wire[path])
    h.update(network.ROBOTS.encode() + b"\n")
    h.update(wire[network.ROBOTS])
    return [sum(map(len, pages.values())), h.hexdigest()]


def live(spider, smoke):
    identity = network.sha(spider.read_bytes())
    env = network.environment()
    version = subprocess.check_output([spider, "--version"], text=True, timeout=10, env=env).strip()
    report = {
        "version": version,
        "sha256": identity,
        "python": platform.python_version(),
        "linux": platform.release(),
        "machine": platform.machine(),
        "config": config(),
        "groups": {},
    }
    for profile in ("sparse",) if smoke else PROFILES:
        with server(profile) as site:
            expected = reference.expected(site.url, len(site.pages))[0]
            rows = []
            for i in range(1 if smoke else ROUNDS):
                for block, case in order(i):
                    row = trial(site, profile, i, block, case, spider, env)
                    verify_row(row, profile, expected, i, block, case)
                    rows.append(row)
            if not smoke:
                report["groups"][profile] = {
                    "origin": site.url,
                    "fixture": fixture_id(site.pages),
                    "rows": rows,
                    "summary": summary(rows),
                }
    require(network.sha(spider.read_bytes()) == identity, "changed executable")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path)
    mode.add_argument("--run", type=Path)
    mode.add_argument("--smoke", action="store_true")
    parser.add_argument("--spider", type=Path)
    args = parser.parse_args()
    if args.verify:
        if args.spider:
            parser.error("verification takes no binary")
        data = json.loads(args.verify.read_bytes())
    else:
        if sys.platform != "linux" or not args.spider or (args.run and args.run.exists()):
            parser.error("use Linux with --spider and a new report path")
        data = live(args.spider.resolve(strict=True), args.smoke)
        if args.smoke:
            print("Checked both schedules with and without monitoring")
            return
    print(f"Verified {verify(data)} crawls")
    if args.run:
        with args.run.open("x") as f:
            json.dump(data, f, separators=(",", ":"))
            f.write("\n")
    for profile, group in data["groups"].items():
        print(profile, json.dumps(group["summary"], indent=2))


if __name__ == "__main__":
    main()
