"""Compare two builds on four full BSR1 windows at each inline body size."""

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
sys.path.insert(0, str(HERE.parent / "secure_frames"))
import paired as p

m = p.m
require = p.require
# Window length, padding per child. Keep the original medium fixture.
PROFILES = {"medium": (64, 504000), "large": (17, 1880000)}
WINDOWS = 4
SAMPLER = HERE / "sample.py"


def config():
    cfg = p.config()
    del cfg["window"]
    cfg["profiles"] = {k: dict(window=w, children=w * WINDOWS, padding=n)
                       for k, (w, n) in PROFILES.items()}
    cfg["sources"].update(m.hashes(dict(experiment=Path(__file__), sampler=SAMPLER)))
    return cfg


def check_budget(pages, window):
    sizes = [len(body) for path, body in pages.items() if path != "/"]
    require(17 <= window <= 64 and sizes and len(sizes) % window == 0, "incomplete BSR1 window")
    require(min(sizes) >= 262144 and max(sizes) <= 2**21 and window * max(sizes) <= 2**25,
            "body outside inline threshold or budget")


def check_row(row, *args):
    base = row.copy()
    trace = base.pop("trace")
    p.check_row(base, *args)
    require(isinstance(trace, list) and len(trace) == row["samples"], "wrong sample count")
    last = 0
    for sample in trace:
        require(isinstance(sample, list) and len(sample) == 3
                and all(type(n) is int for n in sample), "invalid sample")
        stamp, rss, anon = sample
        require(stamp - last >= p.INTERVAL_MS * 1_000_000 and 0 < anon < rss,
                "invalid sample time or resident memory")
        last = stamp
    require(last + row["last_gap_ns"] == row["elapsed_ns"], "wrong exit gap")


def memory(row):
    # Use the same rollup for both components. VmHWM can occur at a different time.
    _, rss, anon = max(row["trace"], key=lambda s: s[2])
    return dict(cli_anon_kib=anon, cli_other_at_anon_peak_kib=rss - anon)


def summary(rows):
    result = p.summary(rows)
    for mode, group in result.items():
        values = {}
        for build in p.BUILDS:
            data = [memory(r) for r in rows if r["mode"] == mode and r["build"] == build]
            values[build] = {k: [d[k] for d in data] for k in data[0]}
            group[build].update({k: median(v) for k, v in values[build].items()})
        for k, after in values["after"].items():
            pairs = list(zip(after, values["before"][k], strict=True))
            group["after_over_before"][k] = dict(
                ratio=round(median(a / b for a, b in pairs), 5),
                lower=sum(a < b for a, b in pairs), equal=sum(a == b for a, b in pairs))
    return result


def verify(report):
    require(set(report) == {"config", "groups", "python", "linux", "machine", "versions", "sha256"},
            "report fields")
    require(p.canonical(report["config"]) == p.canonical(config()), "runner or settings changed")
    require(all(isinstance(report[k], str) and report[k] for k in ("linux", "machine", "python")),
            "runtime metadata")
    hashes = report["sha256"]
    require(set(hashes) == {*p.BUILDS, "pool"} and len(set(hashes.values())) == 3
            and all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values()), "binary hashes")
    require(set(report["versions"]) == set(p.BUILDS)
            and all(re.fullmatch(r"spider \d+\.\d+\.\d+", v) for v in report["versions"].values()),
            "Spider versions")
    require(set(report["groups"]) == set(PROFILES), "profile coverage")
    total = 0
    for name, (window, extra) in PROFILES.items():
        group = report["groups"][name]
        require(set(group) == {"origin", "fixture", "rows", "summary"}, "profile fields")
        origin = group["origin"]
        require(re.fullmatch(r"https://127\.0\.0\.1:[1-9][0-9]{0,4}", origin)
                and int(origin.rsplit(":", 1)[1]) <= 65535, "loopback HTTPS only")
        count = 1 + window * WINDOWS
        require(group["fixture"] == list(m.fingerprint(count, extra)), "fixture changed")
        expected = p.reference.expected(origin, count)[0]
        for row, order in zip(group["rows"], p.plan(), strict=True):
            check_row(row, order, count, expected, hashes)
            total += 1
        require(p.canonical(group["summary"]) == p.canonical(summary(group["rows"])), "summary changed")
    return total


def command(site, mode, paths, window):
    case = "incremental" if mode == "rolling" else "window64"
    cmd = m.command(site, case, paths)
    cmd[cmd.index("--window") + 1] = str(window)
    return cmd


def trial(site, order, paths, env, hashes, window):
    i, mode, build = order
    cmd = command(site, mode, {"spider": paths[build], "pool": paths["pool"]}, window)
    site.clients = m.Arrivals()
    before = m.quota()
    with subprocess.Popen([sys.executable, "-I", "-B", SAMPLER, *cmd], env=env,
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
    checked = m.check_output(site, mode, raw)
    del checked["semantic_sha256"]
    return dict(round=i, mode=mode, build=build, binary_sha256=hashes[build],
                pool_sha256=hashes["pool"], quota_hits=hits, **checked, **json.loads(stats))


def live(paths, smoke):
    hashes = m.hashes(paths)
    require(smoke or len(set(hashes.values())) == 3, "choose different builds")
    versions = {k: subprocess.check_output([paths[k], "--version"], text=True, timeout=10).strip()
                for k in p.BUILDS}
    report = dict(config=config(), groups={}, sha256=hashes, versions=versions,
                  python=platform.python_version(), linux=platform.release(), machine=platform.machine())
    with TemporaryDirectory() as folder:
        tls = m.network.certificate(Path(folder))
        env = m.network.environment(CURL_CA_BUNDLE=str(Path(folder) / "ca.pem"), SPIDER_POOL_MEMFD="0")
        wrapper = Path(folder) / "record-worker"
        wrapper.write_text('#!/bin/sh\necho "$$" > "$SPIDER_MEASURE_PID"\nexec "$SPIDER_MEASURE_HELPER"\n')
        wrapper.chmod(0o700)
        env.update(SPIDER_MEASURE_PID=str(Path(folder) / "worker.pid"),
                   SPIDER_MEASURE_HELPER=str(paths["pool"]))
        for name, (window, extra) in PROFILES.items():
            count = 1 + window * (1 if smoke else WINDOWS)
            pages = m.documents(count, extra)
            check_budget(pages, window)
            with m.origin("https", tls, pages) as site:
                expected = p.reference.expected(site.url, count)[0]
                rows = []
                for order in p.plan(1 if smoke else p.ROUNDS):
                    row = trial(site, order, dict(paths, pool=wrapper), env, hashes, window)
                    check_row(row, order, count, expected, hashes)
                    rows.append(row)
            if not smoke:
                fixture = [sum(map(len, pages.values())), p.reference.digest(pages)]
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
    for name in (*p.BUILDS, "pool"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    paths = {k: getattr(args, k) for k in (*p.BUILDS, "pool")}
    if args.verify:
        if any(paths.values()):
            parser.error("verification takes only a report")
        report = json.loads(args.verify.read_bytes())
    else:
        if sys.platform != "linux" or not all(paths.values()) or args.run and args.run.exists():
            parser.error("use Linux, --before, --after, --pool and a new report path")
        report = live({k: path.resolve(strict=True) for k, path in paths.items()}, args.smoke)
        if args.smoke:
            print("Checked eight single-window HTTPS crawls")
            return
    print(f"Verified {verify(report)} crawls")
    if args.run:
        with args.run.open("x") as output:
            output.write(p.canonical(report) + "\n")
    for name, group in report["groups"].items():
        print(name, json.dumps(group["summary"]))


if __name__ == "__main__":
    main()
