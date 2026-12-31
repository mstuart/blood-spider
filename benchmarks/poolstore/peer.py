"""Compare one Spider build with and without SPIDER_POOL_MEMFD and a custom aiohttp+lxml peer.

Run with --spider ./spider --pool ./spider-pool --rounds 6 > local.json
Check with --verify local.json. The live comparison requires Linux and the peer packages.
First run check.py --smoke ./spider ./spider-pool to check that the host supports the store.
"""
import argparse
from importlib.metadata import version
import json
from pathlib import Path
import platform
import re
from statistics import median
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sustained"))
import run as suite

CASES = ("pipe", "memfd", "peer")
WORK = suite.WORKLOADS["sustained"]


def measure(client, worker, rounds):
    paths = {"spider": client, "pool": worker, "peer": suite.PEER}
    builds = suite.hashes(paths)
    versions = dict(python=platform.python_version(), aiohttp=version("aiohttp"), lxml=version("lxml"))
    pages = suite.documents(*WORK)
    commands = {"pipe": client, "memfd": client, "pool": worker}
    with tempfile.TemporaryDirectory() as tmp:
        tls = suite.network.certificate(Path(tmp))
        ca = str(Path(tmp) / "ca.pem")
        env = suite.network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca)
        env.pop("SPIDER_POOL_MEMFD", None)
        rows = []
        with suite.origin("https", tls, pages) as site:
            for i, case in suite.schedule(CASES, rounds):
                settings = dict(env, SPIDER_POOL_MEMFD="1") if case == "memfd" else env
                row = suite.trial(site, case, commands, settings)
                rows.append(dict(round=i, **row))
    if suite.hashes(paths) != builds:
        raise ValueError("executables or peer changed")
    return dict(sha256=builds, versions=versions, count=len(pages), rounds=rounds,
                body_bytes=sum(map(len, pages.values())), digest=suite.digest(pages),
                https=dict(rows=rows, summary=suite.summarize(rows, CASES)))


def verify(data):
    hashes = data["sha256"]
    if (set(hashes) != {"spider", "pool", "peer"} or
            not all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values()) or
            hashes["peer"] != suite.network.sha(suite.PEER.read_bytes())):
        raise ValueError("invalid executable digest or changed peer")
    rounds = data["rounds"]
    if type(rounds) is not int or rounds < 1 or rounds * len(CASES) != len(data["https"]["rows"]):
        raise ValueError("incorrect number of rounds")
    if data["count"] != WORK[0] or (data["body_bytes"], data["digest"]) != suite.fingerprint(*WORK):
        raise ValueError("fixture mismatch")
    return suite.verify_rows(data["https"], CASES, rounds, data["count"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--pool", type=Path)
    parser.add_argument("--rounds", type=int, default=6, help="use multiples of six to balance order")
    args = parser.parse_args()
    if args.verify:
        data = json.loads(args.verify.read_text())
        n = verify(data)
        rows = data["https"]["rows"]
        hits = sum(r["quota_hits"] for r in rows)
        print(f"Verified {n} sustained HTTPS trials, {hits} CPU quota hits")
        print(data["versions"])
        print(json.dumps(data["https"]["summary"], indent=2))
        groups = {case: [r for r in rows if r["case"] == case] for case in CASES}
        for case in ("pipe", "peer"):
            pairs = list(zip(groups["memfd"], groups[case], strict=True))
            wins = sum(a["ms"] < b["ms"] for a, b in pairs)
            print(f"memfd vs {case} won {wins}/{len(pairs)}",
                  *(f"{key} ratio={median(a[key]/b[key] for a, b in pairs):.3f}"
                    for key in ("ms", "active_ms", "cpu_ms", "rss_kib")))
        return
    if not args.spider or not args.pool or args.rounds < 1 or sys.platform != "linux":
        parser.error("measurement requires Linux, --spider, --pool and a positive number of rounds")
    if not Path("/sys/fs/cgroup/cpu.stat").is_file():
        parser.error("CPU quota tracking requires cgroup v2")
    data = measure(args.spider.resolve(strict=True), args.pool.resolve(strict=True), args.rounds)
    verify(data)
    print(json.dumps(data, separators=(",", ":")))


if __name__ == "__main__":
    main()
