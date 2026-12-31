"""Compare sampled Linux memory for sustained loopback crawls."""

import argparse
import json
import os
import platform
import re
import signal
import subprocess
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "sustained")]
from run import (
    JOBS,
    PEER,
    Arrivals,
    documents,
    fingerprint,
    hashes,
    network,
    origin,
    schedule,
)

import watch

WORKS = {"small": (961, 0), "medium": (257, 504000)}
MODES = {"http": ["window16", "rolling", "peer"], "https": ["window16", "window64", "peer"]}
INCREMENTAL = {"https": ["window64", "incremental", "peer"]}
# Recheck the two published archives against their original fixture
# and driver hashes. Any other report must match the current checkout.
ARCHIVES = {
    "5a9d2728752a2dca78bb2ff2be5faac45959d977f8925e6a24f75c7ba333f88a": (
        "07cbd998c77cb85f8776ba9702b9bd4eb8f5d03a95a52a84e8e65ef88c80915d",
        "990bb1aea62072b5f5d9eb43859eed763526e48311f485de974fa8476e9cfbf9",
    ),
    "ecef963200a25e2dfda23e35f54d98d00af19be0f24e44965ccf701040155516": (
        "2c2e8cb1f1709a8a7e53fda29f7052d1cf697c8576cea3b4704b6b7f25f9361d",
        "a47185e4d5279a3d1b8d5de4ff55bd39a88100f8a13a5c2ccdfb12a4f4867cb3",
    ),
}
FILES = {
    "runner": Path(__file__),
    "monitor": HERE / "watch.py",
    "sustained": HERE.parent / "sustained/run.py",
    "fixture": HERE.parent / "bodies/fixture.py",
    "network": HERE.parent / "field/network.py",
    "server": HERE.parents[1] / "pool/test.py",
    "peer": PEER,
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def quota():
    path = Path("/sys/fs/cgroup/cpu.stat")
    if path.is_file():
        for line in path.read_text().splitlines():
            if line.startswith("nr_throttled "):
                return int(line.split()[1])


def semantic(rows):
    return network.sha(json.dumps(sorted(rows)).encode())


def check_output(site, case, raw):
    visits = [path for path, _, _ in site.clients]
    connections = len({addr for _, addr, _ in site.clients})
    require(connections == JOBS, f"expected four connections, got {connections}")
    require(
        visits[:2] == [network.ROBOTS, "/"] and Counter(visits) == Counter([network.ROBOTS, *site.pages]),
        "incorrect request coverage or robots order",
    )
    rows = [json.loads(line) for line in raw.splitlines()]
    require(all(row["ok"] is True for row in rows), "invalid result")
    actual = [(row["source"], row["data"]["value"]) for row in rows]
    expected = [(site.url + path, f"Title {i}") for i, path in enumerate(site.pages)]
    if case == "peer":
        require(sorted(actual) == sorted(expected), "incorrect peer headings or URLs")
    else:
        require(actual == expected, "incorrect ordered Spider results")
        for row in rows:
            (check,) = row["checks"]
            require(
                check["status"] == "ok"
                and check["confidence"] == 100
                and check["value"] == row["data"]["value"],
                "failed field check",
            )
    return {
        "requests": len(visits),
        "connections": connections,
        "rows": len(rows),
        "output_sha256": network.sha(raw),
        "semantic_sha256": semantic(actual),
    }


def command(site, case, paths):
    if case == "peer":
        return [sys.executable, "-I", "-B", PEER, site.url, str(JOBS)]
    cmd = [
        paths["spider"],
        "crawl",
        site.url + "/",
        "--depth",
        "1",
        "--limit",
        str(len(site.pages)),
        "--stream",
        "--css",
        "h1",
        "--jobs",
        str(JOBS),
        "--window",
        "64" if case in ("window64", "incremental") else "16",
        "--delay-ms",
        "0",
        "--retries",
        "0",
    ]
    if case in ("rolling", "incremental"):
        cmd.append("--rolling")
    if site.url.startswith("https:"):
        cmd.extend(["--https-pool", paths["pool"]])
    return cmd


def trial(site, case, paths, env):
    site.clients = Arrivals()
    cmd = command(site, case, paths)
    before = quota()
    with subprocess.Popen(
        [sys.executable, "-I", "-B", FILES["monitor"], *cmd],
        env=env,
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as proc:
        try:
            raw, stats = proc.communicate(timeout=90)
        except BaseException:
            os.killpg(proc.pid, signal.SIGKILL)
            raise
    after = quota()
    require(proc.returncode == 0, f"{case} failed: {stats[:500]!r}")
    data = json.loads(stats)
    data.update(check_output(site, case, raw))
    data["active_ns"] = data["elapsed_ns"] - (site.clients[0][2] - data.pop("start_ns"))
    data["quota_hits"] = None if before is None else after - before
    return dict(case=case, **data)


def memory(row, scheme):
    expected = 2 if scheme == "https" and row["case"] != "peer" else 1
    peak, together, last = 0, 0, 0
    for sample in row["samples"]:
        stamp, parent, children, rss, processes = sample
        require(all(type(n) is int for n in sample), "noninteger sample")
        require(last < stamp and 1000 * stamp < row["elapsed_ns"], "unordered or late sample")
        require(1 <= processes <= expected and (processes == 1) == (children == 0), "unexpected child count")
        require(parent > 0 and children >= 0 and parent + children <= rss, "invalid sample")
        peak = max(peak, parent + children)
        together += processes == expected
        last = stamp
    require(together > 0, f"{scheme}: never sampled the complete client tree ({len(row['samples'])} samples)")
    return peak, together


def summary(rows, scheme, modes=MODES):
    result = {}
    for case in modes[scheme]:
        trials = [r for r in rows if r["case"] == case]
        hits = [r["quota_hits"] for r in trials]
        result[case] = {
            "tree_pss_kib": median(r["tree_pss_kib"] for r in trials),
            "maxrss_kib": median(r["maxrss_kib"] for r in trials),
            "complete_samples": median(r["complete_samples"] for r in trials),
            "elapsed_ms": round(median(r["elapsed_ns"] for r in trials) / 1e6, 3),
            "active_ms": round(median(r["active_ns"] for r in trials) / 1e6, 3),
            "quota_hits": sum(hits) if None not in hits else None,
        }
    return result


def config(modes=MODES):
    return {
        "jobs": JOBS,
        "sleep_ms": watch.INTERVAL_MS,
        "rescan_ms": watch.RESCAN_MS,
        "memfd": False,
        "modes": modes,
        "sources": hashes(FILES),
    }


def live(paths, rounds, smoke, modes=MODES):
    result = {
        "config": config(modes),
        "rounds": rounds,
        "binaries": hashes(paths),
        "spider": subprocess.check_output([paths["spider"], "--version"], text=True).strip(),
        "python": platform.python_version(),
        "linux": platform.release(),
        "machine": platform.machine(),
        "aiohttp": version("aiohttp"),
        "lxml": version("lxml"),
        "groups": {},
    }
    with TemporaryDirectory() as folder:
        tls = network.certificate(Path(folder))
        ca = str(Path(folder) / "ca.pem")
        env = network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca, SPIDER_POOL_MEMFD="0")
        for name, dims in ({"smoke": (18, 262144)} if smoke else WORKS).items():
            pages = documents(*dims)
            for scheme, cases in modes.items():
                with origin(scheme, tls, pages) as site:
                    if smoke:
                        data = trial(site, "window16", paths, env)
                        memory(data, scheme)
                        continue
                    rows = []
                    for i, case in schedule(cases, rounds):
                        row = dict(round=i, **trial(site, case, paths, env))
                        row["tree_pss_kib"], row["complete_samples"] = memory(row, scheme)
                        rows.append(row)
                    result["groups"][name + "/" + scheme] = {
                        "origin": site.url,
                        "fixture": list(fingerprint(*dims)),
                        "rows": rows,
                        "summary": summary(rows, scheme, modes),
                    }
    require(result["binaries"] == hashes(paths) and result["config"] == config(modes), "inputs changed")
    return result


def valid_rounds(n):
    require(type(n) is int and 6 <= n <= 60 and n % 6 == 0, "rounds must be a multiple of six in 6–60")


def verify(result, digest=None):
    modes = INCREMENTAL if result["config"]["modes"] == INCREMENTAL else MODES
    expected_config = config(modes)
    if digest in ARCHIVES:
        sources = expected_config["sources"]
        sources["runner"], sources["server"] = ARCHIVES[digest]
    require(result["config"] == expected_config, "runner, inputs or settings changed")
    valid_rounds(result["rounds"])
    builds = result["binaries"]
    require(
        set(builds) == {"spider", "pool"}
        and len(set(builds.values())) == 2
        and all(re.fullmatch("[a-f0-9]{64}", h) for h in builds.values()),
        "invalid binaries",
    )
    require(re.fullmatch(r"spider \d+\.\d+\.\d+", result["spider"]), "missing Spider version")
    for key in ("python", "linux", "machine", "aiohttp", "lxml"):
        require(isinstance(result[key], str) and result[key], "missing runtime identity")
    groups = result["groups"]
    require(set(groups) == {name + "/" + scheme for name in WORKS for scheme in modes}, "missing group")
    for name, dims in WORKS.items():
        expected = list(fingerprint(*dims))
        count = dims[0]
        for scheme, cases in modes.items():
            group = groups[name + "/" + scheme]
            require(group["fixture"] == expected, "wrong fixture")
            url = group["origin"]
            require(
                re.fullmatch(scheme + r"://127\.0\.0\.1:[1-9]\d{0,4}", url)
                and int(url.rsplit(":", 1)[1]) <= 65535,
                "invalid loopback origin",
            )
            checked = semantic([(url + path, f"Title {i}") for i, path in enumerate(network.fixture(count))])
            rows = group["rows"]
            require(
                [(r["round"], r["case"]) for r in rows] == list(schedule(cases, result["rounds"])),
                "missing, duplicate or misordered trial",
            )
            for r in rows:
                require(
                    (r["requests"], r["connections"], r["rows"]) == (count + 1, JOBS, count),
                    "bad request, connection or row count",
                )
                require(
                    re.fullmatch("[a-f0-9]{64}", r["output_sha256"]) and r["semantic_sha256"] == checked,
                    "invalid output digest",
                )
                require(
                    all(
                        type(r[k]) is int and r[k] > 0
                        for k in ("elapsed_ns", "active_ns", "maxrss_kib", "complete_samples", "tree_pss_kib")
                    )
                    and r["active_ns"] < r["elapsed_ns"],
                    "invalid memory or timing counter",
                )
                hits = r["quota_hits"]
                require(hits is None or (type(hits) is int and hits >= 0), "invalid quota hits")
                require(
                    memory(r, scheme) == (r["tree_pss_kib"], r["complete_samples"]), "wrong peak or samples"
                )
            require(
                len({r["output_sha256"] for r in rows if r["case"] != "peer"}) == 1,
                "ordered Spider bytes changed",
            )
            require(summary(rows, scheme, modes) == group["summary"], "incorrect summary")
    return sum(len(g["rows"]) for g in groups.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, metavar="REPORT")
    mode.add_argument("--run", type=Path, metavar="REPORT")
    mode.add_argument("--smoke", action="store_true")
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--pool", type=Path)
    parser.add_argument("--rounds", type=int)
    parser.add_argument("--incremental", action="store_true", help="compare streaming and buffered HTTPS window 64")
    args = parser.parse_args()
    if args.incremental and not args.run:
        parser.error("--incremental requires --run")
    if not args.run and args.rounds is not None:
        parser.error("--rounds requires --run")
    digest = None
    if args.verify:
        if args.spider or args.pool:
            parser.error("verification uses only the report")
        raw = args.verify.read_bytes()
        digest = network.sha(raw)
        result = json.loads(raw)
    else:
        if sys.platform != "linux" or not args.spider or not args.pool:
            parser.error("live runs require Linux, --spider and --pool")
        if args.run and args.run.exists():
            parser.error("choose a new report path")
        rounds = 6 if args.rounds is None else args.rounds
        valid_rounds(rounds)
        result = live(
            {"spider": args.spider.resolve(strict=True), "pool": args.pool.resolve(strict=True)},
            rounds,
            args.smoke,
            INCREMENTAL if args.incremental else MODES,
        )
        if args.smoke:
            print("Checked window 16 over HTTP and HTTPS")
            return
    print(f"Verified {verify(result, digest)} crawls")
    if args.run:
        with args.run.open("x") as file:
            json.dump(result, file, separators=(",", ":"))
            file.write("\n")
    print(json.dumps({k: v["summary"] for k, v in result["groups"].items()}, indent=2))


if __name__ == "__main__":
    main()
