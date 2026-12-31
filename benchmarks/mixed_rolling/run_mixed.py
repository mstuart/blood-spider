"""Compare fixed, rolling, and aiohttp crawls on the sustained mixed workload."""

import argparse
from importlib.metadata import version
import json
from pathlib import Path
import platform
import re
from statistics import mean, median
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sustained_peer"))
import account
import run_peer as peer
from run_peer import network, require, s

CASES = {
    "http": ["fixed16", "rolling16", "private16", "peer"],
    "https": ["fixed16", "fixed64", "rolling64", "peer"],
}
GROUPS = [(scheme, jobs) for scheme in CASES for jobs in (4, 16)]
ROUNDS = 8


def config():
    original = peer.config()
    archive = json.loads((peer.HERE / "results.json").read_bytes())
    require(original == archive["config"], "sustained peer inputs changed")
    return dict(sources=original["sources"], extra=s.hashes({"mixed": Path(__file__),
                "account": Path(account.__file__)}), cases=CASES, pages=peer.PAGES,
                rounds=ROUNDS, jobs=original["jobs"], memfd=original["memfd"])


def plan(scheme, smoke=False):
    # Two Williams designs. Balance positions and immediate predecessors
    # within rounds. Reverse the sequence of rounds on the second pass.
    for i in range(1 if smoke else ROUNDS):
        offset = i if i < 4 else 7 - i
        for step in (0, 1, 3, 2):
            yield i, CASES[scheme][(offset + step) % 4]


def command(case, url, jobs, count, paths):
    require(case in CASES[url.split(":")[0]], "unsupported scheduler")
    if case == "peer":
        return peer.command(case, url, jobs, count, paths)
    cmd = peer.command("spider", url, jobs, count, paths)
    if case in ("fixed64", "rolling64"):
        cmd[cmd.index("--window") + 1] = "64"
    if case in ("rolling16", "rolling64"):
        cmd.append("--rolling")
    if case == "private16":
        cmd.append("--rolling-per-worker")
    return cmd


def trial(site, jobs, i, case, paths, env):
    cmd = command(case, site.url, jobs, len(site.pages), paths)
    # The archived runner has no command callback. Override only this lookup
    # for the synchronous trial, leaving its timer and client processes intact.
    with patch.object(peer, "command", new=lambda *_: cmd):
        row = peer.trial(site, jobs, "timing", i, case, paths, env)
    with site.lock:
        robots = site.clients[0][2]
        first = min(a for a, _ in site.spans.values())
        ready = sorted(b for _, b in site.spans.values())
    row["curve_ns"] = [first - robots] + [ready[n - 1] - robots for n in milestones(len(ready))]
    return row


def milestones(children):
    return [*range(100, children, 100), children]


def check_row(row, scheme, jobs, count, outputs, slot):
    i, case = slot
    require(row["case"] == case, "wrong scheduler order")
    base = row.copy()
    curve = base.pop("curve_ns")
    # The original verifier requires ordered discovery bytes for 'spider'.
    base["case"] = "peer" if case == "peer" else "spider"
    peer.check_row(base, "mixed", scheme, jobs, count, outputs, ("timing", i, base["case"]))
    require(len(curve) == 1 + len(milestones(count - 1))
            and all(type(ns) is int and ns > 0 for ns in curve)
            and all(a <= b for a, b in zip(curve, curve[1:]))
            and curve[-1] - curve[0] == sum(row["service_ns"])
            and curve[-1] + row["robots_ns"] <= row["ms"] * 1e6, "invalid service curve")


def summary(rows, scheme, jobs):
    metrics, result = {}, {}
    for case in CASES[scheme]:
        trials = [r for r in rows if r["case"] == case]
        runs = metrics[case] = [peer.metrics(r, scheme, jobs) for r in trials]
        values = result[case] = {k: round(median(v[k] for v in runs), 4) for k in runs[0]}
        values["startup_ms"] = round(median(r["robots_ns"] for r in trials) / 1e6, 4)
        hits = [r["quota_hits"] for r in trials]
        values["quota_hits"] = None if None in hits else sum(hits)
        times = [account.account(r, jobs) for r in trials]
        values["mean_ms"] = {k: round(mean(t[k] for t in times), 4) for k in times[0]}
        curves = zip(*(r["curve_ns"] for r in trials), strict=True)
        values["curve_ms"] = [round(median(ns) / 1e6, 4) for ns in curves]
    ratios = result["ratios"] = {}
    for case in CASES[scheme][:-1]:
        for base in ("peer", *CASES[scheme][:CASES[scheme].index(case)]):
            pair = ratios[f"{case}_over_{base}"] = {}
            for key in ("pps", "active_pps"):
                rates = [a[key] / b[key] for a, b in zip(metrics[case], metrics[base], strict=True)]
                pair[key] = dict(median=round(median(rates), 4), faster=sum(r > 1 for r in rates))
    return result


def verify(data):
    require(set(data) == {"config", "binaries", "spider", "python", "linux", "machine",
                          "aiohttp", "lxml", "groups"}, "unexpected report fields")
    require(data["config"] == config(), "inputs or settings changed")
    builds = data["binaries"]
    require(set(builds) == {"spider", "pool"} and len(set(builds.values())) == 2
            and all(re.fullmatch("[0-9a-f]{64}", h) for h in builds.values()), "invalid binaries")
    require(re.fullmatch(r"spider \d+\.\d+\.\d+", data["spider"]), "invalid Spider version")
    require(all(isinstance(data[k], str) and data[k] for k in ("python", "linux", "machine", "aiohttp", "lxml")),
            "missing runtime")
    groups = data["groups"]
    require(set(groups) == {peer.key("mixed", *g) for g in GROUPS}, "missing group")
    fixture = s.fixture_id(peer.documents("mixed", peer.PAGES))
    total = 0
    for scheme, jobs in GROUPS:
        group = groups[peer.key("mixed", scheme, jobs)]
        require(set(group) == {"origin", "fixture", "rows", "summary"} and group["fixture"] == fixture,
                "wrong fixture or group fields")
        url = group["origin"]
        require(re.fullmatch(scheme + r"://127\.0\.0\.1:[1-9][0-9]{0,4}", url)
                and int(url.rsplit(":", 1)[1]) <= 65535, "invalid origin")
        outputs = s.reference.expected(url, peer.PAGES)
        rows = group["rows"]
        for row, slot in zip(rows, plan(scheme), strict=True):
            check_row(row, scheme, jobs, peer.PAGES, outputs, slot)
            total += 1
        require(group["summary"] == summary(rows, scheme, jobs), "incorrect summary")
    return total


def live(paths, smoke):
    count = 101 if smoke else peer.PAGES
    data = dict(config=config(), binaries=s.hashes(paths), python=platform.python_version(),
                linux=platform.release(), machine=platform.machine(), aiohttp=version("aiohttp"),
                lxml=version("lxml"), groups={})
    with TemporaryDirectory() as folder:
        tls = network.certificate(Path(folder))
        ca = str(Path(folder) / "ca.pem")
        env = network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca, SPIDER_POOL_MEMFD="0")
        data["spider"] = subprocess.check_output([paths["spider"], "--version"], env=env,
                                                 text=True, timeout=10).strip()
        pages = peer.documents("mixed", count)
        for scheme, jobs in GROUPS:
            key = peer.key("mixed", scheme, jobs)
            print(f"Running {key}", file=sys.stderr, flush=True)
            with peer.server("mixed", scheme, tls, pages) as site:
                outputs = s.reference.expected(site.url, count)
                rows = []
                for slot in plan(scheme, smoke):
                    row = trial(site, jobs, *slot, paths, env)
                    check_row(row, scheme, jobs, count, outputs, slot)
                    rows.append(row)
                data["groups"][key] = dict(origin=site.url, fixture=s.fixture_id(pages), rows=rows,
                                           summary=summary(rows, scheme, jobs))
    require(data["binaries"] == s.hashes(paths) and data["config"] == config(), "inputs changed")
    return data


def table(data):
    lines = ["| Transport × jobs | Client | Pages/s | Active pages/s | Startup ms | CPU ms | "
             "vs. Python | Active vs. Python | Active wins | Active vs. fixed |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for scheme, jobs in GROUPS:
        stats = data["groups"][peer.key("mixed", scheme, jobs)]["summary"]
        for case in CASES[scheme]:
            m = stats[case]
            line = (f"| {scheme.upper()} × {jobs} | {case} | {m['pps']:,.0f} | {m['active_pps']:,.0f} | "
                    f"{m['startup_ms']:.1f} | {m['cpu_ms']:.1f} |")
            if case == "peer":
                lines.append(line + " — | — | — | — |")
                continue
            ratio = stats["ratios"][f"{case}_over_peer"]
            active = ratio["active_pps"]
            base = "fixed64" if case == "rolling64" else "fixed16"
            other = stats["ratios"].get(f"{case}_over_{base}")
            fixed = f"{other['active_pps']['median']:.2f}" if other else "—"
            lines.append(line + f" {ratio['pps']['median']:.2f} | {active['median']:.2f} | "
                         f"{active['faster']}/{ROUNDS} | {fixed} |")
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
            print("Checked all 16 mixed configurations on 101 pages")
            return
    print(f"Verified {verify(data)} crawls")
    if args.run:
        with args.run.open("x") as file:
            json.dump(data, file, separators=(",", ":"), allow_nan=False)
            file.write("\n")
    print(table(data))


if __name__ == "__main__":
    main()
