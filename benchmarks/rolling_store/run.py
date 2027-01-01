"""Pair Linux HTTPS rolling crawls with and without the shared body store."""

import argparse
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import re
import shlex
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "small_rolling"))
import run_small as small
from run_small import CHILDREN, SIZES, network, require, s

WINDOWS = {"pipe4": 4, "store4": 4, "pipe16": 16, "store16": 16}
MEMFD = {case: "2" if case.startswith("store") else "0" for case in WINDOWS}
CASES = [*WINDOWS, "peer"]


def config():
    cfg = small.config()
    cfg["sources"].update(s.hashes({"store_runner": Path(__file__)}))
    return dict(cfg, windows=WINDOWS, memfd=MEMFD, timing_rounds=10, memory_rounds=2)


def plan():
    # Williams design for five clients. Reverse each rotation so positions
    # and directed pairs of immediate neighbours occur equally often.
    for i in range(10):
        order = [CASES[(i // 2 + step) % 5] for step in (0, 1, 4, 2, 3)]
        for case in order[::-1] if i % 2 else order:
            yield "timing", i, case
    for i, order in enumerate((CASES, CASES[::-1])):
        for case in order:
            yield "memory", i, case


def trial(site, size, slot, paths, env):
    block, i, case = slot
    client = "peer" if case == "peer" else f"rolling{WINDOWS[case]}"
    row = small.trial(site, (block, i, client), paths, dict(env, SPIDER_POOL_MEMFD=MEMFD.get(case, "0")))
    row["case"] = case
    small.check_row(row, site.url, size, slot)
    return row


def check_protocol(case, headers):
    width = WINDOWS[case]
    seed, children = ("BSM1", "BSM2") if MEMFD[case] == "2" else ("BSP1", "BSI1")
    expected = [["BSP1", 1], [seed, 1]] + [[children, width]] * (CHILDREN // width)
    require(headers == expected, f"{case} negotiation failed: {headers}")


def preflight(site, size, paths, env, folder):
    # exec preserves the pool PID and leaves fd 3 free for its offer.
    # Only these discarded runs copy the CLI's request stream to a file.
    helper, trace = folder / "helper", folder / "headers"
    helper.write_text(f'#!/bin/bash\nexec {shlex.quote(str(paths["pool"]))} "$@" '
                      f'< <(tee {shlex.quote(str(trace))})\n')
    helper.chmod(0o700)
    result = {}
    for case in WINDOWS:
        trace.write_text("")
        trial(site, size, ("timing", 0, case), dict(paths, pool=helper), env)
        headers = [[tag, int(count)] for tag, count, *_ in
                   (line.split() for line in trace.read_text().splitlines() if line.startswith("BS"))]
        check_protocol(case, headers)
        result[case] = headers
    return result


def comparisons(runs, base):
    # All ratios > 1 favour the named client. Invert costs, including PSS.
    result = {}
    for key in ("wall_pps", "steady_pps", "cpu_ms", "tree_pss_mib"):
        pairs = zip(runs[key], base[key], strict=True)
        ratios = [a / b if key.endswith("_pps") else b / a for a, b in pairs]
        result[key] = dict(median=round(median(ratios), 4), wins=sum(v > 1 for v in ratios),
                           rounds=len(ratios))
    return result


def summary(rows):
    # The plan fixes the order of rounds within each client and block.
    runs, result = {}, {}
    for case in CASES:
        timing = [r for r in rows if r["case"] == case and r["block"] == "timing"]
        metrics = [small.metrics(r) for r in timing]
        values = runs[case] = {k: [m[k] for m in metrics] for k in metrics[0]}
        values["tree_pss_mib"] = [s.memory(r, "https")[0] / 1024 for r in rows
                                  if r["case"] == case and r["block"] == "memory"]
        stats = result[case] = {k: round(median(v), 4) for k, v in values.items()}
        hits = [r["quota_hits"] for r in timing]
        stats["quota_hits"] = None if None in hits else sum(hits)
    for case, width in WINDOWS.items():
        result[case]["over_peer"] = comparisons(runs[case], runs["peer"])
        if MEMFD[case] == "2":
            result[case]["over_pipe"] = comparisons(runs[case], runs[f"pipe{width}"])
    return result


def verify(data):
    runtime = {"python", "linux", "machine", "aiohttp", "lxml"}
    require(set(data) == runtime | {"config", "binaries", "spider", "groups", "cpus"}
            and all(isinstance(data[k], str) and data[k] for k in runtime), "missing runtime")
    cpus = data["cpus"]
    require(cpus and all(type(i) is int and i >= 0 for i in cpus)
            and sorted(set(cpus)) == cpus, "invalid CPU affinity")
    require(data["config"] == config(), "inputs or settings changed")
    builds = data["binaries"]
    require(set(builds) == {"spider", "pool"} and len(set(builds.values())) == 2
            and all(re.fullmatch("[a-f0-9]{64}", v) for v in builds.values())
            and re.fullmatch(r"spider \d+\.\d+\.\d+", data["spider"]), "invalid builds")
    require(data["groups"].keys() == SIZES.keys(), "wrong workload coverage")
    total = 0
    for label, size in SIZES.items():
        group = data["groups"][label]
        require(set(group) == {"origin", "fixture", "preflight", "rows", "summary"}
                and group["fixture"] == small.fixture_id(small.fixture(size, CHILDREN + 1)),
                "wrong fixture")
        url = group["origin"]
        require(re.fullmatch(r"https://127\.0\.0\.1:[1-9][0-9]{0,4}", url)
                and int(url.rsplit(":", 1)[1]) <= 65535, "invalid origin")
        require(group["preflight"].keys() == WINDOWS.keys(), "missing preflight")
        for case, headers in group["preflight"].items():
            check_protocol(case, headers)
        for row, slot in zip(group["rows"], plan(), strict=True):
            small.check_row(row, url, size, slot)
            total += 1
        require(group["summary"] == summary(group["rows"]), "wrong summary")
    return total


def live(paths, smoke):
    data = dict(config=config(), binaries=s.hashes(paths), python=platform.python_version(),
                linux=platform.release(), machine=platform.machine(), aiohttp=version("aiohttp"),
                lxml=version("lxml"), cpus=sorted(os.sched_getaffinity(0)), groups={})
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        tls = network.certificate(folder)
        ca = str(folder / "ca.pem")
        env = network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca)
        data["spider"] = subprocess.check_output([paths["spider"], "--version"], env=env,
                                                 timeout=10, text=True).strip()
        for label, size in SIZES.items():
            print(f"Checking {label}", file=sys.stderr, flush=True)
            with network.origin("https", tls) as site:
                site.RequestHandlerClass = small.Handler
                site.bodies = small.fixture(size, CHILDREN + 1)
                headers = preflight(site, size, paths, env, folder)
                rows = [trial(site, size, slot, paths, env) for slot in plan() if not smoke or not slot[1]]
                if smoke:
                    break
                data["groups"][label] = dict(origin=site.url, fixture=small.fixture_id(site.bodies),
                                             preflight=headers, rows=rows, summary=summary(rows))
    require(data["binaries"] == s.hashes(paths) and data["config"] == config()
            and data["cpus"] == sorted(os.sched_getaffinity(0)), "inputs changed")
    return data


def table(data):
    lines = ["| Child | Client | Wall ms | CPU ms | Pages/s | Steady/s | Peak PSS MiB | "
             "Wall vs. pipe | Steady vs. pipe | Wall vs. peer | Steady vs. peer |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for label in SIZES:
        for case in CASES:
            stats = data["groups"][label]["summary"][case]
            cells = [label, case]
            cells.extend(f"{stats[k]:.2f}" for k in
                         ("wall_ms", "cpu_ms", "wall_pps", "steady_pps", "tree_pss_mib"))
            for base in ("over_pipe", "over_peer"):
                for key in ("wall_pps", "steady_pps"):
                    ratio = stats.get(base, {}).get(key)
                    cells.append(f"{ratio['median']:.2f} ({ratio['wins']}/{ratio['rounds']})"
                                 if ratio else "—")
            lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", type=Path)
    mode.add_argument("--verify", type=Path)
    mode.add_argument("--smoke", action="store_true")
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--pool", type=Path)
    args = parser.parse_args()
    if args.verify:
        if args.spider or args.pool:
            parser.error("verification takes only a report")
        data = json.loads(args.verify.read_bytes())
    else:
        if sys.platform != "linux" or not args.spider or not args.pool or (args.run and args.run.exists()):
            parser.error("use Linux with --spider, --pool and a new output path")
        paths = {k: getattr(args, k).resolve(strict=True) for k in ("spider", "pool")}
        data = live(paths, args.smoke)
        if args.smoke:
            print("Checked negotiation and five clients on 8 KiB pages with and without sampling")
            return
    print(f"Verified {verify(data)} crawls and all preflight protocols")
    if args.run:
        with args.run.open("x") as report:
            json.dump(data, report, separators=(",", ":"), allow_nan=False)
            report.write("\n")
    print(table(data))


if __name__ == "__main__":
    main()
