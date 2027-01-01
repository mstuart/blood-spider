"""Pair fixed and rolling keep-going crawls with an ordered aiohttp/lxml peer."""

import argparse
from collections import Counter
from contextlib import contextmanager
from importlib.metadata import version
from itertools import permutations
import json
from math import isfinite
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
sys.path.insert(0, str(HERE.parent / "sustained_peer"))
import run_peer as mixed
from run_peer import network, quota, require, s

JOBS, PAGES, SMALL = 8, 1000, 66
WINDOW = {"http": 16, "https": 64}
CASES = ("fixed", "rolling", "peer")
ORDERS = list(permutations(CASES))
CLIENT, TIMER = HERE / "client.py", HERE / "measure_partial.py"


def config():
    sources = mixed.config()["sources"]
    sources.update(s.hashes(dict(failures=Path(__file__), client=CLIENT, timer=TIMER)))
    return dict(sources=sources, jobs=JOBS, pages=PAGES, window=WINDOW.copy(),
                rounds=len(ORDERS), sample_ms=mixed.watch.INTERVAL_MS, memfd=False)


def plan(smoke=False):
    for i, order in enumerate(ORDERS[:1] if smoke else ORDERS):
        # Alternate which block runs first, reverse the order for memory.
        blocks = ("timing", "memory")
        for block in blocks[::-1] if i % 2 else blocks:
            for case in order if block == "timing" else order[::-1]:
                yield block, i, case


def failures(count):
    return {i: 503 if i % 23 == 0 else 404 for i in range(1, count)
            if i % 23 == 0 or i % 19 == 0 or i == count - 1}


def wires(pages):
    responses = mixed.tail.responses(pages)
    for i, status in failures(len(pages)).items():
        path = f"/p/{i}"
        responses[path] = responses[path].replace(b"200 OK", f"{status} Error".encode(), 1)
    return responses


@contextmanager
def server(scheme, tls, count):
    pages = mixed.documents("mixed", count)
    with mixed.server("mixed", scheme, tls, pages) as site:
        site.wires = wires(pages)
        yield site


def encode(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False).encode() + b"\n"


def expected(url, count, limit=None):
    """Independently predict each success byte, failure index and terminal count."""
    limit = limit or count
    errors = failures(count)
    failed = [dict(index=i, depth=1, kind="http", status=status)
              for i, status in errors.items() if i < limit]
    stats = dict(attempted=limit, succeeded=limit - len(failed), skipped=0, failed=len(failed),
                 pending=count - limit, failures=failed)
    fp = dict(tag="", id="", classes="", itemprop="", parent="", label="", prefix="",
              markers=[], anchor=dict(name="", value=""), repeated=False)
    spider, peer = bytearray(), bytearray()
    for i in range(limit):
        if i in errors:
            continue
        source = url + (f"/p/{i}" if i else "/")
        data = dict(value=f"Title {i}")
        check = dict(name="value", value=data["value"], witness_value="", status="ok",
                     confidence=100, detail="", fingerprint=fp)
        spider.extend(encode(dict(source=source, key="0", ok=True, data=data, checks=[check])))
        peer.extend(encode(dict(source=source, ok=True, data=data)))
    return stats, {"spider": network.sha(spider), "peer": network.sha(peer)}


def command(case, url, count, paths, stats):
    if case == "peer":
        return [sys.executable, "-IB", CLIENT, url, str(JOBS), stats]
    cmd = mixed.command("spider", url, JOBS, count, paths)
    cmd[cmd.index("--window") + 1] = str(WINDOW[url.split(":")[0]])
    return [*cmd, "--keep-going", "--stats", stats, *(["--rolling"] if case == "rolling" else [])]


def invoke(site, env, cmd, stats, case, reference, visits):
    stats.unlink(missing_ok=True)
    site.clients, site.spans, site.peak = s.Arrivals(), {}, 0
    before = quota()
    with subprocess.Popen(cmd, env=env, start_new_session=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            raw, errors = proc.communicate(timeout=60)
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise
    after = quota()
    require(proc.returncode == 0, f"{case} monitor failed: {errors[:500]!r}")
    diagnostic, _, counters = errors.rstrip(b"\n").rpartition(b"\n")
    row = json.loads(counters)
    start = row.pop("start_ns")
    report, digests = reference
    client = "peer" if case == "peer" else "spider"
    message = f"{client}: {report['failed']} child requests failed out of {report['attempted']} attempts"
    require(row["exit"] == 1 and diagnostic == message.encode(), f"{case}: {errors[:500]!r}")
    actual = [path for path, _, _ in site.clients]
    require(actual[:1] == visits[:1] and Counter(actual) == Counter(visits)
            and ("/" not in visits or actual[1] == "/"), "robots order or request coverage")
    require(network.sha(raw) == digests[client], f"{case} returned incorrect ordered output")
    result = json.loads(stats.read_bytes())
    require(encode(result) == encode(report), f"{case} wrong failure stats: {result}")
    row.update(requests=len(actual), rows=len(raw.splitlines()), output_sha256=network.sha(raw),
               stats_sha256=network.sha(encode(result)), quota_hits=None if before is None else after - before,
               connections=len({addr for _, addr, _ in site.clients}))
    if actual:
        row["robots_ns"] = site.clients[0][2] - start
    return row, start


def restart(site, paths, env, folder):
    # End a limited run on a 503. Replay its recorded failures on both resumes.
    count, cut, stats = len(site.pages), 24, folder / "stats"
    complete = expected(site.url, count)
    pages = list(site.pages)
    for case in CASES[:2]:
        journal = folder / case
        for limit, resume, visits, ref in (
            (cut, False, [network.ROBOTS, *pages[:cut]], expected(site.url, count, cut)),
            (count, True, [network.ROBOTS, *pages[cut:]], complete),
            (count, True, [], complete),
        ):
            cmd = command(case, site.url, limit, paths, stats) + ["--journal", journal]
            if resume:
                cmd.append("--resume")
            invoke(site, env, [sys.executable, "-IB", TIMER, "timing", *cmd], stats, case, ref, visits)


def trial(site, paths, env, stats, reference, slot):
    block, i, case = slot
    cmd = command(case, site.url, len(site.pages), paths, stats)
    row, start = invoke(site, env, [sys.executable, "-IB", TIMER, block, *cmd], stats, case,
                        reference, [network.ROBOTS, *site.pages])
    return dict(row, block=block, round=i, case=case, service_ns=mixed.service(site, start, JOBS))


def check_row(row, scheme, reference, slot):
    block, i, case = slot
    stats, digests = reference
    count = stats["attempted"]
    fields = {"round", "case", "block", "rows", "requests", "connections", "exit", "quota_hits",
              "robots_ns", "ms", "service_ns", "output_sha256", "stats_sha256"}
    require(set(row) == fields | ({"cpu_ms", "rss_kib"} if block == "timing" else {"samples"}),
            "trial fields")
    require(all(type(row[k]) is int for k in ("round", "rows", "requests", "connections", "exit", "robots_ns"))
            and (row["block"], row["round"], row["case"]) == slot, "trial order")
    require(row["exit"] == 1 and row["requests"] == count + 1 and row["rows"] == stats["succeeded"]
            and 2 <= row["connections"] <= count, "crawl counts or status")
    require(row["output_sha256"] == digests["peer" if case == "peer" else "spider"]
            and row["stats_sha256"] == network.sha(encode(stats)), "ordered output or failure report")
    hits = row["quota_hits"]
    require(hits is None or (type(hits) is int and hits >= 0), "invalid throttling")
    require(type(row["ms"]) in (int, float) and isfinite(row["ms"])
            and 0 < row["robots_ns"] < row["ms"] * 1e6, "invalid elapsed time")
    hist = row["service_ns"]
    require(len(hist) == JOBS + 1 and all(type(ns) is int and ns >= 0 for ns in hist) and any(hist[2:])
            and sum(hist) <= row["ms"] * 1e6 - row["robots_ns"]
            and sum(n * ns for n, ns in enumerate(hist)) >= sum(mixed.delays(count).values()) * 1e6,
            "invalid or serial service")
    if block == "timing":
        require(type(row["rss_kib"]) is int and row["rss_kib"] > 0
                and type(row["cpu_ms"]) in (int, float) and 0 < row["cpu_ms"] < float("inf"), "usage")
    else:
        mixed.memory(row, scheme == "https" and case != "peer")


def summary(rows, scheme):
    result, runs = {}, {}
    for case in CASES:
        timing, memory = [], []
        hits = []
        for row in rows:
            if row["case"] != case:
                continue
            if row["block"] == "timing":
                timing.append(mixed.metrics(row, scheme, JOBS))
                hits.append(row["quota_hits"])
            else:
                memory.append(mixed.memory(row, scheme == "https" and case != "peer"))
        runs[case] = [dict(a, **b) for a, b in zip(timing, memory, strict=True)]
        values = result[case] = {k: round(median(r[k] for r in runs[case]), 4) for k in runs[case][0]}
        values["quota_hits"] = None if None in hits else sum(hits)
    for base in ("fixed", "peer"):
        paired = result[f"rolling_over_{base}"] = {}
        for metric in ("pps", "active_pps", "tree_pss_kib"):
            rates = [a[metric] / b[metric] for a, b in zip(runs["rolling"], runs[base], strict=True)]
            wins = sum(r < 1 if metric == "tree_pss_kib" else r > 1 for r in rates)
            paired[metric] = dict(median=round(median(rates), 4), wins=wins)
    return result


def fixture_id():
    responses = wires(mixed.documents("mixed", PAGES))
    return network.sha(b"".join(path.encode() + b"\n" + raw for path, raw in responses.items()))


def verify(data):
    require(set(data) == {"config", "binaries", "spider", "python", "aiohttp", "lxml", "linux",
                          "machine", "fixture", "groups"}, "report fields")
    require(data["config"] == config() and data["fixture"] == fixture_id(), "runner or workload changed")
    builds = data["binaries"]
    require(set(builds) == {"spider", "pool"} and len(set(builds.values())) == 2
            and all(re.fullmatch(r"[0-9a-f]{64}", v) for v in builds.values()), "binary hashes")
    require(re.fullmatch(r"spider \d+\.\d+\.\d+", data["spider"])
            and all(isinstance(data[k], str) and data[k] for k in ("python", "aiohttp", "lxml", "linux", "machine")),
            "runtime versions")
    require(data["groups"].keys() == WINDOW.keys(), "missing transport")
    total = 0
    for scheme, group in data["groups"].items():
        require(set(group) == {"origin", "stats", "rows", "summary"}, "group fields")
        url = group["origin"]
        require(re.fullmatch(scheme + r"://127\.0\.0\.1:[1-9][0-9]{0,4}", url)
                and int(url.rsplit(":", 1)[1]) <= 65535, "loopback origin")
        reference = expected(url, PAGES)
        require(encode(group["stats"]) == encode(reference[0]), "incorrect failure list")
        for row, slot in zip(group["rows"], plan(), strict=True):
            check_row(row, scheme, reference, slot)
            total += 1
        require(group["summary"] == summary(group["rows"], scheme), "incorrect summary")
    return total


def live(paths, smoke):
    # Give the Linux monitor time to discover the HTTPS helper even if
    # /proc lists thousands of tasks and task/<tid>/children is absent.
    count = 512 if smoke else PAGES
    data = dict(config=config(), binaries=s.hashes(paths), python=platform.python_version(),
                aiohttp=version("aiohttp"), lxml=version("lxml"), linux=platform.release(),
                machine=platform.machine(), groups={})
    if not smoke:
        data["fixture"] = fixture_id()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        tls = network.certificate(folder)
        ca = str(folder / "ca.pem")
        env = network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca, SPIDER_POOL_MEMFD="0")
        data["spider"] = subprocess.check_output([paths["spider"], "--version"], env=env,
                                                 text=True, timeout=10).strip()
        for scheme in WINDOW:
            print(f"Checking restart and running {scheme} at {JOBS} jobs", file=sys.stderr, flush=True)
            local = folder / scheme
            local.mkdir()
            with server(scheme, tls, SMALL) as site:
                restart(site, paths, env, local)
            with server(scheme, tls, count) as site:
                rows = []
                reference = expected(site.url, count)
                warmups = [] if smoke else [("timing", -1, c) for c in CASES]
                for slot in [*warmups, *plan(smoke)]:
                    row = trial(site, paths, env, local / "stats", reference, slot)
                    check_row(row, scheme, reference, slot)
                    if row["round"] >= 0:
                        rows.append(row)
                data["groups"][scheme] = dict(origin=site.url, stats=reference[0], rows=rows,
                                              summary=summary(rows, scheme))
    require(data["binaries"] == s.hashes(paths) and data["config"] == config(), "inputs changed")
    return data


def table(data):
    lines = ["| Transport | Client | Successes/s | Active successes/s | CPU ms | Peak tree PSS MiB |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for scheme, group in data["groups"].items():
        for case in CASES:
            m = group["summary"][case]
            lines.append(f"| {scheme.upper()} | {case} | {m['pps']:,.0f} | {m['active_pps']:,.0f} | "
                         f"{m['cpu_ms']:.1f} | {m['tree_pss_kib'] / 1024:.2f} |")
    lines.extend(["", "| Rolling vs. | Successes/s | Active successes/s | Peak tree PSS |",
                  "| --- | ---: | ---: | ---: |"])
    for scheme, group in data["groups"].items():
        for base in ("fixed", "peer"):
            ratios = group["summary"][f"rolling_over_{base}"]
            cells = [f"{v['median']:.3f} ({v['wins']}/{len(ORDERS)})"
                     for v in (ratios[k] for k in ("pps", "active_pps", "tree_pss_kib"))]
            lines.append(f"| {scheme.upper()} {base} | " + " | ".join(cells) + " |")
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
        data = live({k: getattr(args, k).resolve(strict=True) for k in ("spider", "pool")}, args.smoke)
        if args.smoke:
            print("Checked journal restart and all clients on HTTP and HTTPS with and without sampling")
            return
    print(f"Verified {verify(data)} measured crawls")
    if args.run:
        with args.run.open("x") as file:
            json.dump(data, file, separators=(",", ":"), allow_nan=False)
            file.write("\n")
    print(table(data))


if __name__ == "__main__":
    main()
