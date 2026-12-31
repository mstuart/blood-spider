"""Verify the optional Linux HTTPS transport comparison, or repeat it on loopback."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import signal
from statistics import median
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sustained"))
import run as suite

ARCHIVE = HERE / "results.json"
DIGEST = "42cf60510aed2fe051bc5604ed32cc9548851de60b4a41a8b662b6bc864b8be6"
CASES = ("prior", "baseline", "fast")
BINARIES = (*CASES, "baseline-pool", "fast-pool")
BLOCKS = {
    "first": (CASES, 12, ("sustained",)),
    "second": (CASES[::-1], 12, ("sustained",)),
    "controls": (CASES, 6, ("medium", "large", "small")),
    "memory": (CASES, 6, ("sustained",)),
}
MEMORY = ("samples", "pss_kib", "rss_sum_kib", "shmem_kib", "worker_kib", "client_kib")


def trial(site, case, paths, env, folder, sample, *, window=16):
    site.clients = suite.Arrivals()
    helper = paths["fast-pool" if case == "fast" else "baseline-pool"]
    env = env.copy()
    env.pop("SPIDER_MEASURE_PID", None)
    if sample:
        marker = folder / "worker.pid"
        marker.write_text("")
        env.update(SPIDER_MEASURE_PID=str(marker), SPIDER_MEASURE_HELPER=str(helper))
        helper = folder / "record-worker"
        helper.write_text('#!/bin/sh\necho "$$" > "$SPIDER_MEASURE_PID"\nexec "$SPIDER_MEASURE_HELPER"\n')
        helper.chmod(0o700)
    cmd = [sys.executable, "-I", "-B", HERE / "timing.py", paths[case], "crawl", site.url + "/",
           "--depth", "1", "--limit", str(len(site.pages)), "--stream", "--css", "h1", "--jobs", "4",
           "--window", str(window), "--delay-ms", "0", "--retries", "0", "--https-pool", helper]
    before = suite.throttle_count()
    with subprocess.Popen(cmd, env=env, start_new_session=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            raw, counters = proc.communicate(timeout=60)
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise
        if proc.returncode:
            raise RuntimeError(f"{case} failed {counters!r}")
    stats = json.loads(counters)
    stats["quota_hits"] = suite.throttle_count() - before
    visits = [path for path, _, _ in site.clients]
    connections = len({peer for _, peer, _ in site.clients})
    if (visits[:2] != [suite.network.ROBOTS, "/"] or connections != 4 or
            Counter(visits) != Counter([suite.network.ROBOTS, *site.pages])):
        raise ValueError(f"unexpected requests for {case}")
    actual = [(r["source"], r["data"]["value"], r["ok"]) for r in map(json.loads, raw.splitlines())]
    expected = [(site.url + path, f"Title {i}", True) for i, path in enumerate(site.pages)]
    if actual != expected or any(ok is not True for _, _, ok in actual):
        raise ValueError(f"unexpected ordered output for {case}")
    setup = (site.clients[0][2] - stats.pop("start_ns")) / 1e6
    active = stats["ms"] - setup
    stats.update(case=case, requests=len(visits), connections=connections, setup_ms=setup,
                 active_ms=active, pps=len(actual)*1000/stats["ms"], active_pps=len(actual)*1000/active,
                 sha=suite.network.sha(raw), semantic_sha=suite.network.sha(json.dumps(sorted(actual)).encode()))
    return stats


def measure(paths):
    if not sys.platform.startswith("linux") or not Path("/proc/self/smaps_rollup").is_file():
        raise RuntimeError("Live runs require Linux with /proc and smaps_rollup")
    if not Path("/sys/fs/cgroup/cpu.stat").is_file():
        raise RuntimeError("Live runs require cgroup v2 CPU statistics")
    result = {"sha256": suite.hashes(paths)}
    for block, (cases, rounds, names) in BLOCKS.items():
        result[block] = {}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            tls = suite.network.certificate(folder)
            ca = str(folder / "ca.pem")
            env = suite.network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca, SPIDER_POOL_MEMFD="1")
            for name in names:
                pages = suite.documents(*suite.WORKLOADS[name])
                with suite.origin("https", tls, pages) as site:
                    rows = [dict(round=i, **trial(site, case, paths, env, folder, block == "memory"))
                            for i, case in suite.schedule(cases, rounds)]
                group = dict(rows=rows, summary=suite.summarize(rows, cases))
                suite.verify_rows(group, cases, rounds, len(pages))
                result[block][name] = dict(count=len(pages), body_bytes=sum(map(len, pages.values())),
                                           digest=suite.digest(pages), https=group)
    if result["sha256"] != suite.hashes(paths):
        raise ValueError("binary changed during measurement")
    return result


def verify(data):
    hashes = data["sha256"]
    if set(hashes) != set(BINARIES) or not all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values()):
        raise ValueError("invalid build identifiers")
    if set(data) != set(BLOCKS) | {"sha256"}:
        raise ValueError("missing or unrecognized block")
    expected = {k: suite.fingerprint(*v) for k, v in suite.WORKLOADS.items()}
    total = hits = 0
    for block, (cases, rounds, names) in BLOCKS.items():
        if set(data[block]) != set(names):
            raise ValueError("incorrect workload list")
        for name in names:
            work = data[block][name]
            if (work["count"] != suite.WORKLOADS[name][0] or
                    (work["body_bytes"], work["digest"]) != expected[name]):
                raise ValueError("incorrect fixture")
            total += suite.verify_rows(work["https"], cases, rounds, work["count"])
            for row in work["https"]["rows"]:
                hits += row["quota_hits"]
                if block == "memory":
                    if any(type(row[k]) is not int or row[k] < 0 for k in MEMORY):
                        raise ValueError("invalid memory sample")
                    if not 0 < row["samples"] or not 0 < row["pss_kib"] <= row["rss_sum_kib"]:
                        raise ValueError("missing or inconsistent memory samples")
                    if (row["shmem_kib"] > 0) != (row["case"] == "fast"):
                        raise ValueError("unexpected shared memory, check that the worker opted in")
    return total, hits


def report(data):
    for block, (_, _, names) in BLOCKS.items():
        for name in names:
            rows = data[block][name]["https"]["rows"]
            groups = {c: [r for r in rows if r["case"] == c] for c in CASES}
            print(block, name)
            keys = MEMORY if block == "memory" else ("ms", "cpu_ms", "rss_kib")
            for case, group in groups.items():
                print(case, *(f"{k}={median(r[k] for r in group):.2f}" for k in keys))
            if block != "memory":
                for case in CASES[:2]:
                    pairs = list(zip(groups["fast"], groups[case], strict=True))
                    wins = sum(a["ms"] < b["ms"] for a, b in pairs)
                    print(f"fast vs {case} won {wins}/{len(pairs)}",
                          *(f"{k} ratio={median(a[k]/b[k] for a,b in pairs):.3f}" for k in keys))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE)
    parser.add_argument("--summary", action="store_true")
    for key in BINARIES:
        parser.add_argument("--" + key, dest=key, type=Path)
    args = parser.parse_args()
    if args.verify:
        raw = args.verify.read_bytes()
        if args.verify.resolve() == ARCHIVE.resolve() and suite.network.sha(raw) != DIGEST:
            raise ValueError("the checked-in comparison changed")
        data = json.loads(raw)
        total, hits = verify(data)
        print(f"Verified {total} HTTPS crawls, {hits} CPU quota hits")
        if args.summary:
            report(data)
    else:
        if not all(vars(args)[k] for k in BINARIES):
            parser.error("supply all five executables or use --verify")
        data = measure({k: vars(args)[k].resolve(strict=True) for k in BINARIES})
        verify(data)
        print(json.dumps(data, separators=(",", ":")))


if __name__ == "__main__":
    main()
