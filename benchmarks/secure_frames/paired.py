"""Compare two Spider builds on buffered and rolling inline HTTPS replies."""

import argparse
import json
import os
from pathlib import Path
import platform
import re
import signal
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "rolling_buffer")]
import compare as reference
from clock import INTERVAL_MS

m = reference.m
require = m.require
BUILDS = ("before", "after")
MODES = ("buffered", "rolling")
ROUNDS = 12
COUNTERS = {
    "rows", "requests", "connections", "elapsed_ns", "total_cpu_us", "cli_cpu_ns",
    "cli_rss_kib", "pool_rss_kib", "samples", "last_gap_ns",
}
FIELDS = COUNTERS | {"round", "mode", "build", "binary_sha256", "pool_sha256",
                     "output_sha256", "quota_hits"}


def plan(rounds=ROUNDS):
    # Adjacent before/after pairs. Balance mode order and build order
    # independently within each four-round block.
    for i in range(rounds):
        for mode in MODES[::-1] if i % 2 else MODES:
            for build in BUILDS[::-1] if i % 4 in (1, 2) else BUILDS:
                yield i, mode, build


def config():
    # Reuse the fixture fingerprints with the unrelated version assertion
    # normalized, so a routine release bump doesn't invalidate a report.
    sources = reference.config()["sources"]
    sources.update(m.hashes({"paired": Path(__file__), "clock": HERE / "clock.py"}))
    return dict(rounds=ROUNDS, jobs=m.JOBS, window=64, depth=1, retries=0, delay_ms=0,
                memfd=False, stream=True, css="h1", sample_ms=INTERVAL_MS,
                profiles={k: list(v) for k, v in m.WORKS.items()}, sources=sources)


def metrics(row):
    return dict(elapsed_ms=row["elapsed_ns"] / 1e6,
                pages_per_second=row["rows"] * 1e9 / row["elapsed_ns"],
                cli_cpu_ms=row["cli_cpu_ns"] / 1e6,
                pool_cpu_ms=(row["total_cpu_us"] * 1000 - row["cli_cpu_ns"]) / 1e6,
                total_cpu_ms=row["total_cpu_us"] / 1000,
                cli_rss_kib=row["cli_rss_kib"], pool_rss_kib=row["pool_rss_kib"])


def summary(rows):
    result = {}
    for mode in MODES:
        group = result[mode] = {}
        values = {}
        for build in BUILDS:
            runs = [r for r in rows if r["mode"] == mode and r["build"] == build]
            data = values[build] = [metrics(r) for r in runs]
            group[build] = {k: round(median(v[k] for v in data), 5) for k in data[0]}
            hits = [r["quota_hits"] for r in runs]
            group[build].update(quota_hits=None if None in hits else sum(hits),
                                min_samples=min(r["samples"] for r in runs),
                                max_last_gap_ms=max(r["last_gap_ns"] for r in runs) / 1e6)
        ratios = group["after_over_before"] = {}
        for k in values["before"][0]:
            pairs = [(a[k], b[k]) for a, b in zip(values["after"], values["before"], strict=True)]
            ratios[k] = dict(ratio=round(median(a / b for a, b in pairs), 5),
                             lower=sum(a < b for a, b in pairs), equal=sum(a == b for a, b in pairs))
    return result


def check_row(row, order, count, expected, hashes):
    _, _, build = order
    require(set(row) == FIELDS and type(row["round"]) is int
            and (row["round"], row["mode"], row["build"]) == order, "wrong trial or order")
    require(row["binary_sha256"] == hashes[build] and row["pool_sha256"] == hashes["pool"],
            "wrong executable")
    for key in COUNTERS:
        require(type(row[key]) is int and row[key] > 0, f"invalid {key}")
    require(row["requests"] == count + 1 and row["connections"] == m.JOBS and row["rows"] == count
            and row["output_sha256"] == expected, "incorrect request count or ordered output")
    require(row["cli_cpu_ns"] < row["total_cpu_us"] * 1000, "missing helper CPU")
    require(row["samples"] * INTERVAL_MS * 1_000_000 + row["last_gap_ns"] <= row["elapsed_ns"],
            "invalid sample timing")
    hits = row["quota_hits"]
    require(hits is None or type(hits) is int and hits >= 0, "invalid throttling count")


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


def verify(report):
    require(set(report) == {"config", "groups", "python", "linux", "machine", "versions", "sha256"},
            "report fields")
    require(canonical(report["config"]) == canonical(config()), "runner or settings changed")
    require(all(isinstance(report[k], str) and report[k] for k in ("linux", "machine", "python")),
            "runtime metadata")
    hashes = report["sha256"]
    require(set(hashes) == {*BUILDS, "pool"} and len(set(hashes.values())) == 3
            and all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values()), "binary hashes")
    require(set(report["versions"]) == set(BUILDS)
            and all(re.fullmatch(r"spider \d+\.\d+\.\d+", v) for v in report["versions"].values()),
            "Spider versions")
    require(set(report["groups"]) == set(m.WORKS), "profile coverage")
    total = 0
    for name, group in report["groups"].items():
        require(set(group) == {"origin", "fixture", "rows", "summary"}, "profile fields")
        origin = group["origin"]
        require(re.fullmatch(r"https://127\.0\.0\.1:[1-9][0-9]{0,4}", origin)
                and int(origin.rsplit(":", 1)[1]) <= 65535, "loopback HTTPS only")
        count, extra = m.WORKS[name]
        require(group["fixture"] == list(m.fingerprint(count, extra)), "fixture changed")
        expected = reference.expected(origin, count)[0]
        for row, order in zip(group["rows"], plan(), strict=True):
            check_row(row, order, count, expected, hashes)
            total += 1
        require(canonical(group["summary"]) == canonical(summary(group["rows"])), "summary changed")
    return total


def trial(site, order, paths, env, hashes):
    i, mode, build = order
    case = "incremental" if mode == "rolling" else "window64"
    cmd = m.command(site, case, {"spider": paths[build], "pool": paths["pool"]})
    site.clients = m.Arrivals()
    before = m.quota()
    with subprocess.Popen([sys.executable, "-I", "-B", HERE / "clock.py", *cmd], env=env,
                          start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            raw, stats = proc.communicate(timeout=60)
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise
    hits = None if before is None else m.quota() - before
    require(proc.returncode == 0, f"{mode} failed: {stats[:1000]!r}")
    checked = m.check_output(site, case, raw)
    del checked["semantic_sha256"]
    return dict(round=i, mode=mode, build=build, binary_sha256=hashes[build],
                pool_sha256=hashes["pool"], quota_hits=hits, **checked, **json.loads(stats))


def live(paths, smoke):
    hashes = m.hashes(paths)
    require(smoke or len(set(hashes.values())) == 3, "choose different builds")
    versions = {k: subprocess.check_output([paths[k], "--version"], text=True, timeout=10).strip()
                for k in BUILDS}
    report = dict(config=config(), groups={}, sha256=hashes, versions=versions,
                  python=platform.python_version(), linux=platform.release(), machine=platform.machine())
    with TemporaryDirectory() as folder:
        tls = m.network.certificate(Path(folder))
        env = m.network.environment(CURL_CA_BUNDLE=str(Path(folder) / "ca.pem"), SPIDER_POOL_MEMFD="0")
        # As in poolstore/compare.py, avoid scanning all of /proc for each helper.
        wrapper = Path(folder) / "record-worker"
        wrapper.write_text('#!/bin/sh\necho "$$" > "$SPIDER_MEASURE_PID"\nexec "$SPIDER_MEASURE_HELPER"\n')
        wrapper.chmod(0o700)
        env.update(SPIDER_MEASURE_PID=str(Path(folder) / "worker.pid"),
                   SPIDER_MEASURE_HELPER=str(paths["pool"]))
        profiles = {"small": (18, 0), "medium": (18, 262144)} if smoke else m.WORKS
        for name, (count, extra) in profiles.items():
            pages = m.documents(count, extra)
            with m.origin("https", tls, pages) as site:
                expected = reference.expected(site.url, count)[0]
                rows = []
                for order in plan(1 if smoke else ROUNDS):
                    row = trial(site, order, dict(paths, pool=wrapper), env, hashes)
                    check_row(row, order, count, expected, hashes)
                    rows.append(row)
            if not smoke:
                fixture = [sum(map(len, pages.values())), reference.digest(pages)]
                report["groups"][name] = dict(origin=site.url, rows=rows, summary=summary(rows),
                                              fixture=fixture)
    require(hashes == m.hashes(paths), "executables changed during comparison")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--run", type=Path)
    action.add_argument("--verify", type=Path)
    action.add_argument("--smoke", action="store_true")
    for name in (*BUILDS, "pool"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    paths = {k: getattr(args, k) for k in (*BUILDS, "pool")}
    if args.verify:
        if any(paths.values()):
            parser.error("verification takes only a report")
        report = json.loads(args.verify.read_bytes())
    else:
        if sys.platform != "linux" or not all(paths.values()) or args.run and args.run.exists():
            parser.error("use Linux, --before, --after, --pool and a new report path")
        report = live({k: p.resolve(strict=True) for k, p in paths.items()}, args.smoke)
        if args.smoke:
            print("Checked eight HTTPS crawls with buffered and rolling replies")
            return
    print(f"Verified {verify(report)} crawls")
    if args.run:
        with args.run.open("x") as output:
            output.write(canonical(report) + "\n")
    for name, group in report["groups"].items():
        print(name, json.dumps(group["summary"]))


if __name__ == "__main__":
    main()
