"""Compare fixed, rolling and per-worker rolling HTTP on one Spider executable.

Run with --spider ./spider and either --smoke or --run FILE. Use --verify FILE
to check a complete report without invoking Spider or starting a server.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import platform
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paired as p
import schedule as s
from schedule import require

# Reuse the balanced schedule and matched ratios from the two-build study.
MODES = {"before": "rolling", "after": "per_worker", "fixed": "fixed"}
FLAGS = {"fixed": [], "rolling": ["--rolling"], "per_worker": ["--rolling-per-worker"]}


def config():
    settings = p.config()
    settings["sources"].update(s.hashes({"connections": Path(__file__)}))
    settings.update(cases={name: flags.copy() for name, flags in FLAGS.items()}, order_slots=MODES.copy())
    return settings


def plan(profile):
    for i, slot in p.plan(profile):
        yield i, MODES[slot]


def summary(rows):
    slots = {mode: slot for slot, mode in MODES.items()}
    result = p.summary([dict(row, variant=slots[row["case"]]) for row in rows])
    return {key.replace("after", "per_worker").replace("before", "rolling"): value
            for key, value in result.items()}


def trial(site, profile, i, case, spider, env):
    # schedule.trial can choose only two CLI modes. Keep its same timer,
    # counters and service intervals, passing the selected flag to Spider.
    site.clients = s.Arrivals()
    if profile in s.DELAYED:
        with site.lock:
            site.wait = dict(zip(list(site.pages)[1:], s.tail.delays(i, profile), strict=True))
            site.peak, site.spans = 0, {}
    cmd = s.command(site, "window16", {"spider": spider}) + FLAGS[case]
    quota = s.tail.quota()
    stats = s.invoke([sys.executable, "-I", "-B", s.TIMER, "plain", *cmd], env)
    hits = None if quota is None else s.tail.quota() - quota
    start = stats.pop("start_ns")
    visits = [path for path, _, _ in site.clients]
    expected = [s.network.ROBOTS, *site.pages]
    require(visits[:2] == expected[:2] and Counter(visits) == Counter(expected),
            "robots or request coverage")
    spans = []
    if profile in s.DELAYED:
        with site.lock:
            require(site.active == 0 and 0 < site.peak <= s.JOBS, "server concurrency")
            spans = [[a - start, b - start] for a, b in (site.spans[path] for path in site.wait)]
    return dict(stats, round=i, block="plain", case=case, args=cmd[1:], requests=len(visits),
                connections=len({peer for _, peer, _ in site.clients}), quota_hits=hits,
                robots_ns=site.clients[0][2] - start, spans_ns=spans)


def check_row(profile, row, url, expected, digest, i, case):
    require(set(row) == (p.FIELDS - {"variant"} | {"args"}), "trial fields")
    require(row["binary_sha256"] == digest, "wrong build")
    args = ["crawl", url + "/", "--depth", "1", "--limit", str(s.PROFILES[profile][0]),
            "--stream", "--css", "h1", "--jobs", "4", "--window", "16", "--delay-ms", "0",
            "--retries", "0", *FLAGS[case]]
    require(row["args"] == args, "wrong command")
    s.verify_row(row, profile, expected, i, "plain", case)
    require(row["elapsed_ns"] > row["robots_ns"], "empty active interval")


def verify_group(profile, group, digest):
    require(set(group) == {"origin", "fixture", "rows", "summary"}, "profile fields")
    url = group["origin"]
    require(re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}", url)
            and int(url.rsplit(":", 1)[1]) <= 65535, "loopback only")
    require(group["fixture"] == list(s.fingerprint(*s.PROFILES[profile])), "fixture drift")
    expected = s.reference.expected(url, s.PROFILES[profile][0])[0]
    rows = group["rows"]
    for row, (i, case) in zip(rows, plan(profile), strict=True):
        check_row(profile, row, url, expected, digest, i, case)
    require(p.canonical(group["summary"]) == p.canonical(summary(rows)), "summary drift")
    return len(rows)


def verify(report):
    require(set(report) == {"config", "groups", "python", "linux", "machine", "version", "sha256"},
            "report fields")
    require(p.canonical(report["config"]) == p.canonical(config()), "runner or settings changed")
    require(set(report["groups"]) == set(s.PROFILES), "profile coverage")
    require(all(isinstance(report[k], str) and report[k] for k in ("linux", "machine", "python")),
            "runtime")
    require(re.fullmatch(r"spider \d+\.\d+\.\d+", report["version"])
            and re.fullmatch("[0-9a-f]{64}", report["sha256"]), "build identity")
    return sum(verify_group(name, group, report["sha256"]) for name, group in report["groups"].items())


def live(spider, smoke):
    env = s.network.environment()
    digest = s.network.sha(spider.read_bytes())
    version = subprocess.check_output([spider, "--version"], text=True, timeout=10, env=env).strip()
    report = dict(config=config(), groups={}, python=platform.python_version(), linux=platform.release(),
                  machine=platform.machine(), version=version, sha256=digest)
    for profile in ("sparse",) if smoke else s.PROFILES:
        with s.server(profile) as site:
            expected = s.reference.expected(site.url, len(site.pages))[0]
            rows = []
            for i, case in plan(profile):
                if smoke and i:
                    break
                row = trial(site, profile, i, case, spider, env)
                row["binary_sha256"] = digest
                check_row(profile, row, site.url, expected, digest, i, case)
                rows.append(row)
            if not smoke:
                report["groups"][profile] = dict(origin=site.url, fixture=s.fixture_id(site.pages),
                                                 rows=rows, summary=summary(rows))
    require(s.network.sha(spider.read_bytes()) == digest, "executable changed")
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
        report = json.loads(args.verify.read_bytes())
    else:
        if sys.platform != "linux" or not args.spider or (args.run and args.run.exists()):
            parser.error("use Linux with --spider and a new report path")
        report = live(args.spider.resolve(strict=True), args.smoke)
        if args.smoke:
            print("Checked fixed, rolling and per-worker rolling HTTP on one sparse round")
            return
    print(f"Verified {verify(report)} crawls")
    if args.run:
        with args.run.open("x") as output:
            output.write(p.canonical(report) + "\n")
    for profile, group in report["groups"].items():
        print(profile, json.dumps(group["summary"]))


if __name__ == "__main__":
    main()
