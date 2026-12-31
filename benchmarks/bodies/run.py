#!/usr/bin/env python3
"""Compare large response bodies in two Spider builds or verify recorded development runs."""

import argparse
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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fixture import digest, documents, network, origin


ARCHIVE = HERE / "results.json"
# Pages including the index, padding per child, paired rounds per protocol.
WORKLOADS = {"medium": (65, 504_000, 8), "large": (17, 1_450_000, 6)}
SCHEMES = ("http", "https")
CASES = ("window", "borrow")
METRICS = ("ms", "cpu_ms", "rss_kib", "faults")
BUILD_DIGEST = "73f9a33117c498ca2e6925450bd4a79864025b3cbd61b3f8a0b1688ffe2da8b9"
# Digests of the original JSON exports, before combining the two experiments.
ORIGINAL = {
    "medium": "668a960332077282f488d2193ca77a6e8fd8dc2f204bedab40d6e4d286bfbfa9",
    "large": "f741b0725b8e19d4355dd2a8c587f9f22aec6f3b6a8d6d52854f8cda95fb1b09",
}


def order(rounds):
    for i in range(rounds):
        for case in CASES if i % 2 == 0 else reversed(CASES):
            yield i, case


def summarize(rows):
    summary = {}
    for scheme in SCHEMES:
        for case in CASES:
            runs = [r for r in rows if (r["scheme"], r["case"]) == (scheme, case)]
            summary[f"{scheme}-{case}"] = {
                metric: round(median(r[metric] for r in runs), 3) for metric in (*METRICS, "round")
            }
    return summary


def verify_workload(data, config):
    rounds = config[2]
    if (data["pages"], data["bytes_added"], data["rounds"]) != config:
        raise ValueError("unexpected workload size")
    rows = data["rows"]
    schedule = [(scheme, i, case) for scheme in SCHEMES for i, case in order(rounds)]
    if [(r["scheme"], r["round"], r["case"]) for r in rows] != schedule:
        raise ValueError("missing or misordered sample")
    for row in rows:
        if type(row["round"]) is not int:
            raise ValueError("expected an integer round index")
        for key in METRICS:
            value = row[key]
            if type(value) not in (float, int) or not isfinite(value) or value <= 0:
                raise ValueError(f"invalid {key}")
        if type(row["rss_kib"]) is not int or type(row["faults"]) is not int:
            raise ValueError("expected integer counters")
        if not re.fullmatch("[0-9a-f]{64}", row["sha"]):
            raise ValueError("invalid output hash")
    for scheme in SCHEMES:
        if len({r["sha"] for r in rows if r["scheme"] == scheme}) != 1:
            raise ValueError(f"{scheme} output differed across builds or rounds")
    if data["summary"] != summarize(rows):
        raise ValueError("medians do not match samples")


def verify(data, original=False):
    hashes = data["sha256"]
    if set(hashes) != {*CASES, "pool"} or not all(
        re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values()
    ):
        raise ValueError("missing or malformed executable hash")
    if hashes["window"] == hashes["borrow"]:
        raise ValueError("expected distinct builds")
    if original and network.sha(json.dumps(hashes, sort_keys=True).encode()) != BUILD_DIGEST:
        raise ValueError("development build hashes changed")
    if set(data["fixture_sha256"]) != set(WORKLOADS) or set(data["workloads"]) != set(WORKLOADS):
        raise ValueError("missing or unexpected workload")
    for name, config in WORKLOADS.items():
        sample = data["workloads"][name]
        verify_workload(sample, config)
        if digest(documents(*config[:2])) != data["fixture_sha256"][name]:
            raise ValueError(f"{name} fixture changed")
        if original:
            raw = (json.dumps(sample, indent=2) + "\n").encode()
            if network.sha(raw) != ORIGINAL[name]:
                raise ValueError(f"{name} development samples changed")


def trial(site, binary, pool, env):
    site.clients = []
    cmd = [sys.executable, "-I", "-B", HERE / "timed.py", binary, "crawl", site.url + "/",
           "--depth", "1", "--limit", str(len(site.pages)), "--stream", "--css", "h1",
           "--jobs", "4", "--window", "16", "--delay-ms", "0", "--retries", "0"]
    if site.url.startswith("https://"):
        cmd.extend(["--https-pool", pool])
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=env, start_new_session=True) as child:
        try:
            raw, counters = child.communicate(timeout=50)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            raise
        if child.returncode:
            raise RuntimeError(counters.decode(errors="replace"))
    paths = [path for path, _ in site.clients]
    if paths[:2] != [network.ROBOTS, "/"] or len({peer for _, peer in site.clients}) != 4:
        raise ValueError("expected robots, index and four reused connections")
    network.verify(site, raw, paths, [network.ROBOTS, *site.pages])
    return {**json.loads(counters), "sha": network.sha(raw)}


def measure(paths, folder):
    hashes = {name: network.sha(path.read_bytes()) for name, path in paths.items()}
    tls = network.certificate(folder)
    env = network.environment(CURL_CA_BUNDLE=str(folder / "ca.pem"), SSL_CERT_FILE=str(folder / "ca.pem"))
    data = {"sha256": hashes, "fixture_sha256": {}, "workloads": {}}
    for name, (count, extra, rounds) in WORKLOADS.items():
        pages = documents(count, extra)
        data["fixture_sha256"][name] = digest(pages)
        rows = []
        for scheme in SCHEMES:
            with origin(scheme, tls, pages) as site:
                for i, case in order(rounds):
                    result = trial(site, paths[case], paths["pool"], env)
                    rows.append({"case": case, **result, "scheme": scheme, "round": i})
        data["workloads"][name] = {
            "rounds": rounds, "pages": count, "bytes_added": extra, "summary": summarize(rows), "rows": rows
        }
    if any(network.sha(path.read_bytes()) != hashes[name] for name, path in paths.items()):
        raise ValueError("an executable changed during measurement")
    verify(data)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", nargs="?", type=Path, const=ARCHIVE)
    for flag in ("baseline", "spider", "pool"):
        parser.add_argument("--" + flag, type=Path)
    args = parser.parse_args()
    if args.verify:
        if any((args.baseline, args.spider, args.pool)):
            parser.error("--verify cannot be combined with measurement flags")
        verify(json.loads(args.verify.read_text()), original=args.verify.resolve() == ARCHIVE)
        pairs = len(SCHEMES) * sum(rounds for _, _, rounds in WORKLOADS.values())
        print(f"Verified {pairs} paired HTTP and HTTPS crawls ({pairs * len(CASES)} samples)")
        return
    if sys.platform != "linux" or not all((args.baseline, args.spider, args.pool)):
        parser.error("measurement requires Linux, --baseline, --spider and --pool")
    paths = {name: path.resolve(strict=True) for name, path in
             zip((*CASES, "pool"), (args.baseline, args.spider, args.pool))}
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(measure(paths, Path(tmp)), indent=2))


if __name__ == "__main__":
    main()
