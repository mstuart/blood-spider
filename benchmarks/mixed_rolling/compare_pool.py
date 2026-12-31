"""Compare two HTTPS helpers on one Spider executable and a mixed loopback site."""

import argparse
from collections import Counter
import json
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_mixed as mixed
from run_mixed import network, peer, require, s

CASES = ["fixed16", "rolling64"]
POOLS = ["before", "after"]
JOBS, ROUNDS = 16, 8
METRICS = ("pps", "active_pps", "cpu_ms")


def config():
    base = mixed.config()
    sources = {**base["sources"], **base["extra"], **s.hashes({"compare_pool": Path(__file__)})}
    return dict(sources=sources, pages=peer.PAGES, rounds=ROUNDS, cases=CASES, pools=POOLS,
                scheme="https", jobs=JOBS, memfd=False)


def plan(smoke=False):
    for i in range(1 if smoke else ROUNDS):
        # Reverse helper order every round, pair order every two rounds.
        for case in CASES[::-1] if i % 4 >= 2 else CASES:
            for pool in POOLS[::-1] if i % 2 else POOLS:
                yield i, case, pool


def summary(rows):
    result = {}
    for case in CASES:
        stats = result[case] = {}
        runs = {}
        for pool in POOLS:
            trials = [r for r in rows if r["case"] == case and r["pool"] == pool]
            values = runs[pool] = [peer.metrics(r, "https", JOBS) for r in trials]
            medians = {k: round(median(v[k] for v in values), 4) for k in METRICS}
            counts = Counter(r["connections"] for r in trials)
            hits = [r["quota_hits"] for r in trials]
            stats[pool] = dict(medians, connections={str(k): counts[k] for k in sorted(counts)},
                               quota_hits=None if None in hits else sum(hits))
        ratios = stats["after_over_before"] = {}
        for k in METRICS:
            pairs = zip(runs["after"], runs["before"], strict=True)
            ratios[k] = round(median(a[k] / b[k] for a, b in pairs), 4)
        for k in ("pps", "active_pps"):
            pairs = zip(runs["after"], runs["before"], strict=True)
            ratios[k + "_wins"] = sum(a[k] > b[k] for a, b in pairs)
    return result


def check_builds(builds):
    require(set(builds) == {"spider", *POOLS} and len(set(builds.values())) == 3
            and all(re.fullmatch("[0-9a-f]{64}", h) for h in builds.values()),
            "need three distinct executable digests")


def verify(data):
    require(set(data) == {"config", "binaries", "spider", "python", "linux", "machine",
                          "origin", "fixture", "rows", "summary"}, "unexpected report fields")
    require(data["config"] == config(), "inputs or settings changed")
    check_builds(data["binaries"])
    require(re.fullmatch(r"spider \d+\.\d+\.\d+", data["spider"]), "invalid Spider version")
    require(all(isinstance(data[k], str) and data[k] for k in ("python", "linux", "machine")),
            "missing runtime")
    url = data["origin"]
    require(re.fullmatch(r"https://127\.0\.0\.1:[1-9][0-9]{0,4}", url)
            and int(url.rsplit(":", 1)[1]) <= 65535, "invalid origin")
    require(data["fixture"] == s.fixture_id(peer.documents("mixed", peer.PAGES)), "wrong fixture")
    outputs = s.reference.expected(url, peer.PAGES)
    for row, (i, case, pool) in zip(data["rows"], plan(), strict=True):
        base = row.copy()
        require(base.pop("pool", None) == pool, "wrong helper order")
        mixed.check_row(base, "https", JOBS, peer.PAGES, outputs, (i, case))
    require(data["summary"] == summary(data["rows"]), "incorrect summary")
    return len(data["rows"])


def live(paths, smoke):
    data = dict(config=config(), binaries=s.hashes(paths), python=platform.python_version(),
                linux=platform.release(), machine=platform.machine(), rows=[])
    check_builds(data["binaries"])
    count = 101 if smoke else peer.PAGES
    pages = peer.documents("mixed", count)
    with TemporaryDirectory() as folder:
        tls = network.certificate(Path(folder))
        ca = str(Path(folder) / "ca.pem")
        env = network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca, SPIDER_POOL_MEMFD="0")
        data["spider"] = subprocess.check_output([paths["spider"], "--version"], env=env,
                                                 text=True, timeout=10).strip()
        with peer.server("mixed", "https", tls, pages) as site:
            data.update(origin=site.url, fixture=s.fixture_id(pages))
            outputs = s.reference.expected(site.url, count)
            for i, case, pool in plan(smoke):
                selected = dict(spider=paths["spider"], pool=paths[pool])
                row = mixed.trial(site, JOBS, i, case, selected, env)
                mixed.check_row(row, "https", JOBS, count, outputs, (i, case))
                data["rows"].append(dict(row, pool=pool))
    require(data["binaries"] == s.hashes(paths) and data["config"] == config(), "inputs changed")
    data["summary"] = summary(data["rows"])
    return data


def table(data):
    lines = ["| Schedule | Helper | Connections × runs | Pages/s | Active pages/s | CPU ms | Quota hits |",
             "| --- | --- | --- | ---: | ---: | ---: | ---: |"]
    for case in CASES:
        for pool in POOLS:
            m = data["summary"][case][pool]
            counts = ", ".join(f"{n} × {m['connections'][n]}" for n in sorted(m["connections"], key=int))
            hits = "—" if m["quota_hits"] is None else m["quota_hits"]
            lines.append(f"| {case} | {pool} | {counts} | {m['pps']:,.0f} | {m['active_pps']:,.0f} | "
                         f"{m['cpu_ms']:.1f} | {hits} |")
    lines += ["", "| After / before | Rate | Wins | Active rate | Active wins | CPU |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for case in CASES:
        r = data["summary"][case]["after_over_before"]
        lines.append(f"| {case} | {r['pps']:.3f} | {r['pps_wins']}/{ROUNDS} | {r['active_pps']:.3f} | "
                     f"{r['active_pps_wins']}/{ROUNDS} | {r['cpu_ms']:.3f} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", type=Path)
    mode.add_argument("--verify", type=Path)
    mode.add_argument("--smoke", action="store_true")
    names = ["spider", *POOLS]
    for name in names:
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    paths = {k: getattr(args, k) for k in names if getattr(args, k)}
    if args.verify:
        if paths:
            parser.error("verification takes only a report")
        data = json.loads(args.verify.read_bytes())
    else:
        if sys.platform != "linux" or len(paths) != 3 or (args.run and args.run.exists()):
            parser.error("use Linux with --spider, --before, --after and a new output path")
        data = live({k: path.resolve(strict=True) for k, path in paths.items()}, args.smoke)
        if args.smoke:
            print("Checked both helpers and both schedules on 101 pages")
            return
    print(f"Verified {verify(data)} crawls")
    if args.run:
        with args.run.open("x") as file:
            json.dump(data, file, separators=(",", ":"), allow_nan=False)
            file.write("\n")
    print(table(data))


if __name__ == "__main__":
    main()
