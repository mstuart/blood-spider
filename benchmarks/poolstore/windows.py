"""Compare four-job HTTPS windows with one helper and the sustained fixture."""
import argparse
from importlib.metadata import version
import json
from pathlib import Path
import platform
import re
from statistics import median
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare

suite = compare.suite
ARCHIVE = Path(__file__).with_suffix(".json")
DIGEST = "0e3300b49f5cadc21b03b6efb671e21b77a638c82eb09fd27e29bac8925fe545"
WINDOWS = {"before4": 4, "after4": 4, "after8": 8, "after16": 16}


def measure(binaries, workload, rounds, samples, peer):
    paths = {case: binaries["baseline" if case == "before4" else "spider"] for case in WINDOWS}
    paths["baseline-pool"] = binaries["pool"]
    versions = dict(python=platform.python_version())
    if peer:
        binaries["peer"] = suite.PEER
        versions.update(aiohttp=version("aiohttp"), lxml=version("lxml"))
    pages = suite.documents(*suite.WORKLOADS[workload])
    result = dict(sha256=suite.hashes(binaries), versions=versions, workload=workload, count=len(pages),
                  body_bytes=sum(map(len, pages.values())), digest=suite.digest(pages))
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        tls = suite.network.certificate(folder)
        ca = str(folder / "ca.pem")
        env = suite.network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca, SPIDER_POOL_MEMFD="1")
        with suite.origin("https", tls, pages) as site:
            for block, n in (("timing", rounds), ("memory", samples)):
                cases = list(WINDOWS)
                if block == "timing" and peer:
                    cases.append("peer")
                rows = []
                for i, case in suite.schedule(cases, n):
                    if case == "peer":
                        stats = suite.trial(site, case, {}, env)
                    else:
                        stats = compare.trial(site, case, paths, env, folder, block == "memory",
                                              window=WINDOWS[case])
                    rows.append(dict(round=i, **stats))
                result[block] = dict(rounds=n, rows=rows, summary=suite.summarize(rows, cases))
    if result["sha256"] != suite.hashes(binaries):
        raise ValueError("a binary or the peer changed")
    return result


def verify(data):
    builds = data["sha256"]
    required = {"baseline", "spider", "pool"}
    if set(builds) not in (required, required | {"peer"}) or any(
            not re.fullmatch("[0-9a-f]{64}", value) for value in builds.values()):
        raise ValueError("invalid build identifiers")
    if builds["baseline"] == builds["spider"]:
        raise ValueError("provide two different CLI builds")
    if "peer" in builds and builds["peer"] != suite.network.sha(suite.PEER.read_bytes()):
        raise ValueError("peer changed")
    work = suite.WORKLOADS[data["workload"]]
    if data["count"] != work[0] or (data["body_bytes"], data["digest"]) != suite.fingerprint(*work):
        raise ValueError("incorrect fixture")
    for block in ("timing", "memory"):
        group = data[block]
        cases = list(WINDOWS)
        if block == "timing" and "peer" in builds:
            cases.append("peer")
        n = group["rounds"]
        if type(n) is not int or n < 1 or n * len(cases) != len(group["rows"]):
            raise ValueError("incorrect round count")
        suite.verify_rows(group, cases, n, work[0])
    if data["memory"]["rows"][0]["sha"] != data["timing"]["rows"][0]["sha"]:
        raise ValueError("timing and memory outputs differ")
    for row in data["memory"]["rows"]:
        if any(type(row[k]) is not int or row[k] <= 0 for k in compare.MEMORY):
            raise ValueError("missing samples or shared memory, check worker opt-in")
        if not row["shmem_kib"] <= row["pss_kib"] <= row["rss_sum_kib"]:
            raise ValueError("inconsistent memory sample")


def read_verified(path):
    raw = path.read_bytes()
    if path.resolve() == ARCHIVE.resolve() and suite.network.sha(raw) != DIGEST:
        raise ValueError("the checked-in comparison changed")
    data = json.loads(raw)
    verify(data)
    return data


def report(data):
    for block in ("timing", "memory"):
        group = data[block]
        keys = ("ms", "cpu_ms", "active_ms", "pps") if block == "timing" else compare.MEMORY
        print(block, group["rounds"], "rounds, CPU quota hits", sum(r["quota_hits"] for r in group["rows"]))
        groups = {case: [r for r in group["rows"] if r["case"] == case] for case in group["summary"]}
        for case, rows in groups.items():
            print(case, *(f"{k}={median(r[k] for r in rows):.2f}" for k in keys))
            if case != "after4":
                pairs = list(zip(groups["after4"], rows, strict=True))
                metric = "ms" if block == "timing" else "pss_kib"
                wins = sum(a[metric] < b[metric] for a, b in pairs)
                ratio = median(a[metric] / b[metric] for a, b in pairs)
                print(f"  after4/{case} paired {metric} ratio {ratio:.3f}, lower in {wins}/{len(rows)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE)
    for name in ("baseline", "spider", "pool"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--workload", choices=suite.WORKLOADS, default="sustained")
    parser.add_argument("--rounds", type=int, help="timing rounds, defaults to twice the case count")
    parser.add_argument("--samples", type=int, default=4, help="separate memory rounds per Spider case")
    parser.add_argument("--peer", action="store_true", help="also time the aiohttp and lxml client")
    args = parser.parse_args()
    if args.verify:
        report(read_verified(args.verify))
        return
    paths = {"baseline": args.baseline, "spider": args.spider, "pool": args.pool}
    if not all(paths.values()) or sys.platform != "linux" or not Path("/sys/fs/cgroup/cpu.stat").is_file():
        parser.error("provide --baseline, --spider and --pool on Linux with cgroup v2")
    rounds = args.rounds if args.rounds is not None else 2 * (len(WINDOWS) + int(args.peer))
    if rounds < 1 or args.samples < 1:
        parser.error("rounds and samples must be positive")
    data = measure({k: p.resolve(strict=True) for k, p in paths.items()}, args.workload, rounds, args.samples, args.peer)
    verify(data)
    print(json.dumps(data, separators=(",", ":")))


if __name__ == "__main__":
    main()
