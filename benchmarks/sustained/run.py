"""Compare two Spider builds with the field benchmark's aiohttp/lxml crawler."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import re
import signal
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bodies"))
from fixture import documents, digest, network, origin, responses

ARCHIVE = HERE / "results.json"
ORIGINAL = "1d93aeb3bc9819994a177486fa3c4c0d48842cdb8dd17c230c1ccdd4df98c077"
PEER = HERE.parent / "field" / "peer_client.py"
WORKLOADS = {"large": (17, 1_450_000), "medium": (65, 504_000),
             "small": (1000, 0), "sustained": (129, 1_450_000)}
REPEAT = ("large", "medium", "sustained")
SCHEMES = ("http", "https")
METRICS = ("ms", "cpu_ms", "active_ms", "pps", "active_pps", "rss_kib", "faults")
JOBS = 4


class Arrivals(list):
    """Timestamp the request as soon as the fixture reads its headers."""
    def append(self, event):
        super().append((*event, perf_counter_ns()))


def schedule(cases, rounds):
    for i in range(rounds):
        period, offset = divmod(i, len(cases))
        order = cases[::-1] if period % 2 else cases
        for case in order[offset:] + order[:offset]:
            yield i, case


def blocks(builds):
    cases = ["baseline", "owned", "peer"]
    if "lean" in builds:
        cases.append("lean")
    return {"forward": (cases, len(cases), WORKLOADS),
            "reverse": (cases[::-1], len(cases), WORKLOADS),
            "repeat": (["baseline", "owned"], 12, REPEAT)}


def summarize(rows, cases):
    return {case: {key: round(median(row[key] for row in rows if row["case"] == case), 2)
                   for key in METRICS} for case in cases}


def throttle_count():
    path = Path("/sys/fs/cgroup/cpu.stat")
    if path.is_file():
        for line in path.read_text().splitlines():
            if line.startswith("nr_throttled "):
                return int(line.split()[1])
    return 0


def trial(site, case, paths, env):
    site.clients = Arrivals()
    if case == "peer":
        cmd = [sys.executable, "-I", "-B", PEER, site.url, str(JOBS)]
    else:
        cmd = [paths[case], "crawl", site.url + "/", "--depth", "1", "--limit", str(len(site.pages)),
               "--stream", "--css", "h1", "--jobs", str(JOBS), "--window", "16", "--delay-ms", "0",
               "--retries", "0"]
        if site.url.startswith("https://"):
            cmd.extend(["--https-pool", paths["pool"]])
    before = throttle_count()
    with subprocess.Popen([sys.executable, "-I", "-B", HERE / "timing.py", *cmd], env=env,
                          start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            raw, counters = proc.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            raise
        if proc.returncode:
            raise RuntimeError(f"{case} failed: {counters!r}")
    stats = json.loads(counters)
    stats["quota_hits"] = throttle_count() - before
    visits = [path for path, _, _ in site.clients]
    connections = len({peer for _, peer, _ in site.clients})
    if (visits[:2] != [network.ROBOTS, "/"] or connections != JOBS
            or Counter(visits) != Counter([network.ROBOTS, *site.pages])):
        raise ValueError(f"{case} request order, coverage or connection count mismatch")
    rows = [json.loads(line) for line in raw.splitlines()]
    actual = [(r["source"], r["data"]["value"], r["ok"]) for r in rows]
    expected = [(site.url + path, f"Title {i}", True) for i, path in enumerate(site.pages)]
    if any(ok is not True for _, _, ok in actual) or sorted(actual) != sorted(expected):
        raise ValueError(f"{case} source, heading or success mismatch")
    if case != "peer" and actual != expected:
        raise ValueError("Spider did not preserve discovery order")
    setup = (site.clients[0][2] - stats.pop("start_ns")) / 1e6
    active = stats["ms"] - setup
    stats.update(case=case, requests=len(visits), connections=connections, setup_ms=setup,
                 active_ms=active, pps=len(actual) * 1000 / stats["ms"], active_pps=len(actual) * 1000 / active,
                 sha=network.sha(raw), semantic_sha=network.sha(json.dumps(sorted(actual)).encode()))
    return stats


def hashes(paths):
    return {name: network.sha(path.read_bytes()) for name, path in paths.items()}


def measure(paths):
    data = {"sha256": hashes(paths)}
    for block, (cases, rounds, names) in blocks(paths).items():
        data[block] = {}
        with tempfile.TemporaryDirectory() as tmp:
            tls = network.certificate(Path(tmp))
            ca = str(Path(tmp) / "ca.pem")
            env = network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca)
            for name in names:
                pages = documents(*WORKLOADS[name])
                work = {"count": len(pages), "body_bytes": sum(map(len, pages.values())), "digest": digest(pages)}
                for scheme in SCHEMES:
                    with origin(scheme, tls, pages) as site:
                        rows = [dict(round=i, **trial(site, case, paths, env)) for i, case in schedule(cases, rounds)]
                    work[scheme] = {"summary": summarize(rows, cases), "rows": rows}
                data[block][name] = work
    if data["sha256"] != hashes(paths):
        raise ValueError("an executable or peer script changed during measurement")
    return data


def fingerprint(count, extra):
    # Recreate the body fixture one page at a time for low-memory offline checks.
    expected = sha256()
    total = 0
    for path, body in network.fixture(count).items():
        if path != "/":
            body += b"x" * extra
        total += len(body)
        wire = responses({path: body})
        expected.update(path.encode() + b"\n")
        expected.update(wire[path])
    expected.update(network.ROBOTS.encode() + b"\n")
    expected.update(wire[network.ROBOTS])
    return total, expected.hexdigest()


def verify_rows(group, cases, rounds, count):
    rows = group["rows"]
    if [(r["round"], r["case"]) for r in rows] != list(schedule(cases, rounds)):
        raise ValueError("missing, duplicated or misordered run")
    for r in rows:
        if r["requests"] != count + 1 or r["connections"] != JOBS:
            raise ValueError("incorrect request or connection count")
        for key in (*METRICS, "setup_ms"):
            if type(r[key]) not in (int, float) or not isfinite(r[key]) or r[key] <= 0:
                raise ValueError(f"invalid {key}")
        for key in ("round", "rss_kib", "faults", "quota_hits"):
            if type(r[key]) is not int or r[key] < 0:
                raise ValueError(f"invalid {key}")
        if (r["ms"] - r["setup_ms"] != r["active_ms"] or r["pps"] != count * 1000 / r["ms"]
                or r["active_pps"] != count * 1000 / r["active_ms"]):
            raise ValueError("inconsistent timing or rate")
        if not all(re.fullmatch("[0-9a-f]{64}", r[k]) for k in ("sha", "semantic_sha")):
            raise ValueError("invalid output digest")
    if len({r["semantic_sha"] for r in rows}) != 1 or len({r["sha"] for r in rows if r["case"] != "peer"}) != 1:
        raise ValueError("checked row values or ordered Spider bytes differ")
    if group["summary"] != summarize(rows, cases):
        raise ValueError("medians differ from the samples")
    return len(rows)


def verify(data):
    builds = data["sha256"]
    required = {"baseline", "owned", "pool", "peer"}
    if set(builds) not in (required, required | {"lean"}) or len(set(builds.values())) != len(builds):
        raise ValueError("missing or duplicate build")
    if builds["peer"] != network.sha(PEER.read_bytes()) or not all(
            re.fullmatch("[0-9a-f]{64}", h) for h in builds.values()):
        raise ValueError("peer changed or invalid build digest")
    expected = {name: fingerprint(*config) for name, config in WORKLOADS.items()}
    total = 0
    for block, (cases, rounds, names) in blocks(builds).items():
        if set(data[block]) != set(names):
            raise ValueError("unexpected workloads")
        for name in names:
            work = data[block][name]
            if work["count"] != WORKLOADS[name][0] or (work["body_bytes"], work["digest"]) != expected[name]:
                raise ValueError("fixture mismatch")
            for scheme in SCHEMES:
                total += verify_rows(work[scheme], cases, rounds, work["count"])
    return total


def comparison(data):
    cases = blocks(data["sha256"])["forward"][0]
    pooled = {}
    for name in WORKLOADS:
        pooled[name] = {}
        for scheme in SCHEMES:
            rows = data["forward"][name][scheme]["rows"] + data["reverse"][name][scheme]["rows"]
            pooled[name][scheme] = summarize(rows, cases)
    repeat = {name: {scheme: data["repeat"][name][scheme]["summary"] for scheme in SCHEMES}
              for name in REPEAT}
    return {"comparison": pooled, "repeat": repeat}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE)
    parser.add_argument("--summary", action="store_true", help="print medians with --verify")
    for flag in ("baseline", "spider", "pool", "lean"):
        parser.add_argument("--" + flag, type=Path)
    args = parser.parse_args()
    if args.verify:
        if any((args.baseline, args.spider, args.pool, args.lean)):
            parser.error("--verify does not accept measurement flags")
        raw = args.verify.read_bytes()
        data = json.loads(raw)
        total = verify(data)
        if (args.verify.resolve() == HERE / "guarded.json" and
                network.sha(raw) != "3edf7f907d7d26924016544a9e0032d1cedee5e310b669be9ffc6cf5edb0872f"):
            raise ValueError("integrated samples changed")
        if (args.verify.resolve() == HERE / "recheck-0.17.1.json" and
                network.sha(raw) != "ef52b22cbc68ded7b34f7617b481e08f3b0d857d2dd0a67984a4db42c004b5e2"):
            raise ValueError("0.17.1 samples changed")
        if args.verify.resolve() == ARCHIVE and network.sha(raw) != ORIGINAL:
            raise ValueError("development samples changed")
        if args.summary:
            print(json.dumps(comparison(data), indent=2))
        else:
            print(f"Verified {total} HTTP and HTTPS crawls across {len(WORKLOADS)} workloads")
        return
    if args.summary:
        parser.error("--summary requires --verify")
    if sys.platform != "linux" or not all((args.baseline, args.spider, args.pool)):
        parser.error("measurement requires Linux, --baseline, --spider and --pool")
    paths = {"baseline": args.baseline, "owned": args.spider, "pool": args.pool, "peer": PEER}
    if args.lean:
        paths["lean"] = args.lean
    data = measure({name: p.resolve(strict=True) for name, p in paths.items()})
    verify(data)
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
