"""Compare single-origin Spider and aiohttp/lxml crawls with separate timing and memory runs."""

import argparse
from collections import Counter
from contextlib import contextmanager
from importlib.metadata import version
from itertools import product
import json
from math import isfinite
import os
from pathlib import Path
import platform
import re
import signal
import subprocess
import sys
from statistics import median
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scheduling"))
import schedule as s
from schedule import network, require, tail
from measure import PEER, quota, semantic, watch

TIMERS = {"timing": HERE.parent / "sustained/timing.py", "memory": HERE / "monitor.py"}
ROUNDS = {"timing": 6, "memory": 2}
CASES = ("spider", "peer")
GROUPS = list(product(("narrow", "mixed"), ("http", "https"), (4, 16)))
PAGES = 1000
FIELDS = {"round", "case", "block", "requests", "rows", "connections", "service_ns",
          "quota_hits", "robots_ns", "ms", "output_sha256", "semantic_sha256"}


def config():
    # The scheduling study already fingerprints the shared fixture and
    # neutralizes the unrelated version assertion in pool/test.py.
    sources = s.reference.config()["sources"]
    sources.update(s.hashes(dict(TIMERS, peer_runner=Path(__file__), schedule=Path(s.__file__),
                                 delay=Path(tail.__file__))))
    return dict(sources=sources, rounds=ROUNDS.copy(), pages=PAGES, window=16,
                jobs=[4, 16], memfd=False, sample_ms=watch.INTERVAL_MS)


def documents(profile, count):
    pages = network.fixture(count)
    if profile == "mixed":
        # Keep the seed, linked paths and extracted titles of the original fixture.
        # Move some titles deeper into the document and add nested HTML.
        paragraph = b"<p>See the <strong>installation guide</strong> for supported platforms.</p>"
        for i, path in enumerate(list(pages)[1:], 1):
            blocks = 6800 if i % 100 == 0 else 760 if i % 10 == 0 else 0
            pages[path] = b"<main>" + paragraph * blocks + pages[path] + b"</main>"
    return pages


def delays(count):
    return {f"/p/{i}": 12 if i % 23 == 0 else 1 for i in range(1, count)}


@contextmanager
def server(profile, scheme, tls, pages):
    if profile == "narrow":
        with s.origin(scheme, tls, pages) as site:
            yield site
    else:
        with network.origin(scheme, tls) as site:
            site.RequestHandlerClass = tail.Timed
            site.pages, site.wires = pages, tail.responses(pages)
            site.wait = delays(len(pages))
            yield site


def plan(smoke=False):
    for block, rounds in ROUNDS.items():
        for i in range(1 if smoke else rounds):
            for case in CASES[::-1] if i % 2 else CASES:
                yield block, i, case


def command(case, url, jobs, count, paths):
    if case == "peer":
        return [sys.executable, "-I", "-B", PEER, url, str(jobs)]
    cmd = [paths["spider"], "crawl", url + "/", "--depth", "1", "--limit", str(count),
           "--stream", "--css", "h1", "--jobs", str(jobs), "--window", "16",
           "--delay-ms", "0", "--retries", "0"]
    if url.startswith("https:"):
        cmd.extend(["--https-pool", paths["pool"]])
    return cmd


def service(site, start, jobs):
    # Bucket nanoseconds by simultaneous server sleeps. This counts time
    # before writes, independently of TCP connection reuse.
    with site.lock:
        require(site.active == 0 and site.spans.keys() == site.wait.keys(), "incomplete service")
        events = []
        for path, delay in site.wait.items():
            a, b = site.spans[path]
            require(a > start and b - a >= delay * 1_000_000, "short service")
            events.extend(((a, 1), (b, -1)))
        events.sort()
        histogram = [0] * (jobs + 1)
        last, active, peak = events[0][0], 0, 0
        for stamp, change in events:
            histogram[active] += stamp - last
            active += change
            require(0 <= active <= jobs, "excess origin concurrency")
            peak = max(peak, active)
            last = stamp
        require(peak == site.peak, "incorrect service overlap")
        return histogram


def trial(site, jobs, block, i, case, paths, env):
    site.clients = s.Arrivals()
    if hasattr(site, "wait"):
        site.spans, site.peak = {}, 0
    cmd = command(case, site.url, jobs, len(site.pages), paths)
    before = quota()
    with subprocess.Popen([sys.executable, "-I", "-B", TIMERS[block], *cmd], env=env,
                          start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            raw, counters = proc.communicate(timeout=60)
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise
    after = quota()
    require(proc.returncode == 0, f"{case} failed: {counters[:500]!r}")
    stats = json.loads(counters)
    start = stats.pop("start_ns")
    visits = [path for path, _, _ in site.clients]
    expected = [network.ROBOTS, *site.pages]
    require(visits[:2] == expected[:2] and Counter(visits) == Counter(expected), "request coverage")
    actual = []
    for row in map(json.loads, raw.splitlines()):
        require(row["ok"] is True, "failed extraction")
        actual.append((row["source"], row["data"]["value"]))
    require(sorted(actual) == sorted((site.url + path, f"Title {n}")
                                     for n, path in enumerate(site.pages)), "wrong URLs or headings")
    return dict(stats, block=block, round=i, case=case, requests=len(visits), rows=len(actual),
                connections=len({addr for _, addr, _ in site.clients}),
                service_ns=service(site, start, jobs) if hasattr(site, "wait") else [],
                quota_hits=None if before is None else after - before,
                robots_ns=site.clients[0][2] - start, output_sha256=network.sha(raw),
                semantic_sha256=semantic(actual))


def memory(row, pooled):
    last = complete = client = helper = tree = 0
    for stamp, main, worker, pss in row["samples"]:
        require(all(type(v) is int for v in (stamp, main, worker, pss))
                and last < stamp < row["ms"] * 1000, "invalid sample clock")
        require(main > 0 and worker >= 0 and (pooled or worker == 0)
                and 0 < pss <= main + worker, "invalid process memory")
        last = stamp
        complete += bool(worker) == pooled
        client, helper, tree = max(client, main), max(helper, worker), max(tree, pss)
    require(complete > 0, "never observed the complete client tree")
    values = dict(client_rss_kib=client, tree_pss_kib=tree, complete_samples=complete)
    if pooled:
        values["pool_rss_kib"] = helper
    return values


def metrics(row, scheme, jobs):
    if row["block"] == "memory":
        return memory(row, scheme == "https" and row["case"] == "spider")
    ms = row["ms"]
    active = ms - row["robots_ns"] / 1e6
    values = dict(ms=ms, active_ms=active, pps=row["rows"] * 1000 / ms,
                  active_pps=row["rows"] * 1000 / active, cpu_ms=row["cpu_ms"],
                  wait4_rss_kib=row["rss_kib"], connections=row["connections"])
    if histogram := row["service_ns"]:
        values["peak_service"] = max(n for n, ns in enumerate(histogram) if ns)
        values["busy_fraction"] = sum(n * ns for n, ns in enumerate(histogram)) / (jobs * sum(histogram))
    return values


def summary(rows, scheme, jobs):
    result = {}
    for block in ROUNDS:
        groups = {}
        for case in CASES:
            trials = [r for r in rows if r["block"] == block and r["case"] == case]
            group = groups[case] = [metrics(r, scheme, jobs) for r in trials]
            values = {k: round(median(v[k] for v in group), 4) for k in group[0]}
            hits = [r["quota_hits"] for r in trials]
            values["quota_hits"] = None if None in hits else sum(hits)
            result[block + "_" + case] = values
        if block == "timing":
            for key in ("pps", "active_pps"):
                ratios = [a[key] / b[key] for a, b in zip(groups["spider"], groups["peer"], strict=True)]
                result["spider_over_peer_" + key] = dict(median=round(median(ratios), 4),
                                                        faster=sum(v > 1 for v in ratios))
    return result


def check_row(row, profile, scheme, jobs, count, outputs, slot):
    block, _, case = slot
    counters = {"cpu_ms", "rss_kib", "faults"} if block == "timing" else {"samples"}
    require(set(row) == FIELDS | counters, "wrong trial fields")
    require(all(type(row[k]) is int for k in ("round", "requests", "rows", "connections", "robots_ns"))
            and (row["block"], row["round"], row["case"]) == slot, "trial order or counts")
    require((row["requests"], row["rows"]) == (count + 1, count)
            and 1 <= row["connections"] <= count + 1,
            f"wrong crawl counts for {case}, {row['connections']} connections with {jobs} jobs")
    require(row["semantic_sha256"] == outputs[1] and re.fullmatch("[0-9a-f]{64}", row["output_sha256"]),
            "semantic output or digest")
    if case == "spider":
        require(row["output_sha256"] == outputs[0], "wrong ordered Spider output")
    hits = row["quota_hits"]
    require(hits is None or (type(hits) is int and hits >= 0), "invalid throttling")
    require(type(row["ms"]) in (float, int) and isfinite(row["ms"])
            and 0 < row["robots_ns"] < row["ms"] * 1e6, "invalid clock")
    if profile == "mixed":
        histogram = row["service_ns"]
        require(len(histogram) == jobs + 1 and all(type(v) is int and v >= 0 for v in histogram)
                and sum(histogram) <= row["ms"] * 1e6 - row["robots_ns"]
                and sum(n * ns for n, ns in enumerate(histogram)) >= sum(delays(count).values()) * 1e6,
                "invalid server overlap")
    else:
        require(row["service_ns"] == [], "unexpected service times")
    if block == "timing":
        require(type(row["cpu_ms"]) in (float, int) and 0 < row["cpu_ms"] < float("inf")
                and all(type(row[k]) is int and row[k] > 0 for k in ("rss_kib", "faults")),
                "invalid timing counters")
    else:
        memory(row, scheme == "https" and case == "spider")


def key(profile, scheme, jobs):
    return f"{profile}/{scheme}/{jobs}"


def verify(data):
    require(set(data) == {"config", "binaries", "spider", "python", "linux", "machine",
                          "aiohttp", "lxml", "groups"}, "report fields")
    require(data["config"] == config(), "runner or settings changed")
    builds = data["binaries"]
    require(set(builds) == {"spider", "pool"} and len(set(builds.values())) == 2
            and all(re.fullmatch("[0-9a-f]{64}", h) for h in builds.values()), "invalid build identity")
    require(re.fullmatch(r"spider \d+\.\d+\.\d+", data["spider"]), "invalid Spider version")
    require(all(isinstance(data[k], str) and data[k] for k in ("aiohttp", "lxml", "python", "linux", "machine")),
            "missing runtime")
    groups = data["groups"]
    require(set(groups) == {key(*g) for g in GROUPS}, "missing group")
    fixtures = {}
    total = 0
    for profile, scheme, jobs in GROUPS:
        group = groups[key(profile, scheme, jobs)]
        require(set(group) == {"origin", "fixture", "rows", "summary"}, "group fields")
        if profile not in fixtures:
            fixtures[profile] = s.fixture_id(documents(profile, PAGES))
        require(group["fixture"] == fixtures[profile], "wrong fixture")
        url = group["origin"]
        require(re.fullmatch(scheme + r"://127\.0\.0\.1:[1-9][0-9]{0,4}", url)
                and int(url.rsplit(":", 1)[1]) <= 65535, "invalid origin")
        outputs = s.reference.expected(url, PAGES)
        rows = group["rows"]
        for row, slot in zip(rows, plan(), strict=True):
            check_row(row, profile, scheme, jobs, PAGES, outputs, slot)
            total += 1
        require(group["summary"] == summary(rows, scheme, jobs), "incorrect summary")
    return total


def live(paths, smoke):
    count = 101 if smoke else PAGES
    data = dict(config=config(), binaries=s.hashes(paths), python=platform.python_version(),
                linux=platform.release(), machine=platform.machine(), aiohttp=version("aiohttp"),
                lxml=version("lxml"), groups={})
    with TemporaryDirectory() as folder:
        tls = network.certificate(Path(folder))
        ca = str(Path(folder) / "ca.pem")
        env = network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca, SPIDER_POOL_MEMFD="0")
        data["spider"] = subprocess.check_output([paths["spider"], "--version"], env=env,
                                                 text=True, timeout=10).strip()
        for profile, scheme, jobs in GROUPS:
            if smoke and (profile, scheme, jobs) not in (("narrow", "http", 4), ("mixed", "https", 16)):
                continue
            if not smoke:
                print(f"Running {key(profile, scheme, jobs)}", file=sys.stderr, flush=True)
            pages = documents(profile, count)
            with server(profile, scheme, tls, pages) as site:
                rows = []
                outputs = s.reference.expected(site.url, count)
                for slot in plan(smoke):
                    row = trial(site, jobs, *slot, paths, env)
                    check_row(row, profile, scheme, jobs, count, outputs, slot)
                    rows.append(row)
                data["groups"][key(profile, scheme, jobs)] = dict(origin=site.url, fixture=s.fixture_id(pages),
                                                                 rows=rows, summary=summary(rows, scheme, jobs))
    require(data["binaries"] == s.hashes(paths) and data["config"] == config(), "inputs changed")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", type=Path)
    mode.add_argument("--verify", type=Path)
    mode.add_argument("--smoke", action="store_true")
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--pool", type=Path)
    args = parser.parse_args()
    if args.verify:
        if args.spider or args.pool:
            parser.error("verification takes only a report")
        data = json.loads(args.verify.read_bytes())
    else:
        if sys.platform != "linux" or not args.spider or not args.pool or (args.run and args.run.exists()):
            parser.error("use Linux with --spider, --pool and a new output path")
        paths = {k: getattr(args, k).resolve(strict=True) for k in ("spider", "pool")}
        data = live(paths, args.smoke)
        if args.smoke:
            print("Checked both clients on HTTP and HTTPS with and without memory sampling")
            return
    print(f"Verified {verify(data)} crawls")
    if args.run:
        with args.run.open("x") as file:
            json.dump(data, file, separators=(",", ":"), allow_nan=False)
            file.write("\n")
    for name, group in data["groups"].items():
        print(name, json.dumps(group["summary"]))


if __name__ == "__main__":
    main()
