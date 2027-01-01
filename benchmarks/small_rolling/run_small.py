"""Compare rolling HTTPS windows with aiohttp/lxml on fixed-size loopback pages."""

import argparse
from functools import lru_cache
from importlib.metadata import version
from itertools import permutations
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
sys.path.insert(0, str(HERE.parent / "mixed_rolling"))
import run_mixed as mixed
from run_mixed import network, peer, require, s

JOBS, CHILDREN = 4, 64
SIZES = {"8 KiB": 8192, "512 KiB": 524288, "1.8 MiB": 1887437}
BUDGET = 32 * 1024**2
WINDOWS = {"rolling4": 4, "rolling16": 16, "rolling64": 64}
OBSERVER = HERE / "observe.py"
CLOCKS = ("first_ns", "child_ns", "last_ns", "elapsed_ns", "cpu_us")
expected_output = lru_cache(maxsize=16)(s.reference.expected)


def config():
    sources = s.config()["sources"]
    sources.update(s.hashes(dict(small_runner=Path(__file__), observer=OBSERVER,
                                 mixed=Path(mixed.__file__), peer_runner=Path(peer.__file__))))
    return dict(sources=sources, jobs=JOBS, children=CHILDREN, sizes=SIZES, windows=WINDOWS,
                budget=BUDGET, memfd=False, sample_ms=peer.watch.INTERVAL_MS,
                rescan_ms=peer.watch.RESCAN_MS)


def cases(size):
    return [case for case, width in WINDOWS.items() if width * size <= BUDGET] + ["peer"]


def plan(size):
    eligible = cases(size)
    if len(eligible) == 4:
        for i, case in mixed.plan("https"):
            yield "timing", i, eligible[mixed.CASES["https"].index(case)]
    else:
        # For three clients every permutation occurs once.
        for i, order in enumerate(permutations(eligible)):
            for case in order:
                yield "timing", i, case
    for i, order in enumerate([eligible, eligible[::-1]]):
        for case in order:
            yield "memory", i, case


def command(case, url, count, paths):
    if case == "peer":
        return peer.command("peer", url, JOBS, count, paths)
    cmd = mixed.command("rolling64", url, JOBS, count, paths)
    cmd[cmd.index("--window") + 1] = str(WINDOWS[case])
    return cmd


def fixture(size, count):
    # Share the paragraph across all child responses. In particular, avoid
    # allocating two copies of a 115 MiB corpus for the large-page server.
    seed = network.fixture(count)["/"]
    paragraph = b"<p>" + b"data " * ((size - 64) // 5) + b"</p>"
    bodies = {network.ROBOTS: (b"User-agent: *\nDisallow: /private\n",), "/": (seed,)}
    for i in range(1, count):
        title = f"<h1>Title {i}</h1>".encode()
        bodies[f"/p/{i}"] = (paragraph, title.rjust(size - len(paragraph)))
    return bodies


def fixture_id(bodies):
    # Record the ordered path and chunk hashes without rehashing the same
    # immutable paragraph for each URL.
    parts, manifest = {}, []
    for path, chunks in bodies.items():
        for chunk in chunks:
            if id(chunk) not in parts:
                parts[id(chunk)] = network.sha(chunk)
        manifest.append([path, [parts[id(chunk)] for chunk in chunks]])
    return network.sha(json.dumps(manifest).encode())


class Handler(network.Fixture):
    def respond(self, site, path):
        if path not in site.bodies:
            self.send_error(404)
            return
        chunks = site.bodies[path]
        self.send_response(200)
        self.send_header("Content-Type", "text/plain" if path == network.ROBOTS else "text/html")
        self.send_header("Content-Length", str(sum(map(len, chunks))))
        self.end_headers()
        for chunk in chunks:
            self.wfile.write(chunk)


def invoke(cmd, env):
    with subprocess.Popen(cmd, start_new_session=True, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            data, err = proc.communicate(timeout=65)
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise
    return proc.returncode, data, err


def peer_digest(url, order):
    rows = []
    for i in order:
        source = url + (f"/p/{i}" if i else "/")
        rows.append(json.dumps(dict(source=source, data=dict(value=f"Title {i}"), ok=True)))
    return network.sha(("\n".join(rows) + "\n").encode())


def trial(site, slot, paths, env):
    block, i, case = slot
    count = len(site.bodies) - 1
    site.clients = s.Arrivals()
    cmd = command(case, site.url, count, paths)
    if block == "probe":
        code, raw, err = invoke(cmd, env)
        stats = dict(error=err.decode().strip())
    else:
        before = peer.quota()
        code, output, err = invoke([sys.executable, "-I", "-B", OBSERVER, block, *cmd], env)
        require(code == 0 and not err, f"{case} failed: {err[:500]!r}")
        stats = json.loads(output)
        raw = stats.pop("output").encode()
        stats = {k: stats[k] for k in (CLOCKS if block == "timing" else ("elapsed_ns", "samples"))}
        stats["quota_hits"] = None if before is None else peer.quota() - before
    with site.lock:
        requests = [path for path, _, _ in site.clients]
        connections = len({addr for _, addr, _ in site.clients})
    rows = [json.loads(line) for line in raw.splitlines()]
    require(all(r["ok"] is True for r in rows), "failed extraction")
    pairs = [(r["source"], r["data"]["value"]) for r in rows]
    if case == "peer":
        order = {site.url + path: n for n, path in enumerate(list(site.bodies)[1:])}
        stats["order"] = [order[source] for source, _ in pairs]
    return dict(stats, case=case, block=block, round=i, exit=code, rows=len(rows),
                requests=requests, connections=connections, output_sha256=network.sha(raw),
                semantic_sha256=peer.semantic(pairs))


def check_row(row, url, size, slot, count=CHILDREN + 1):
    block, i, case = slot
    fields = {"case", "block", "round", "rows", "exit", "connections", "requests",
              "semantic_sha256", "output_sha256"}
    if block == "probe":
        fields.add("error")
    else:
        fields.add("quota_hits")
        fields.update(CLOCKS if block == "timing" else ("samples", "elapsed_ns"))
    if case == "peer":
        fields.add("order")
    require(set(row) == fields and (row["block"], row["round"], row["case"]) == slot,
            "wrong trial or fields")
    require(all(type(row[k]) is int for k in ("round", "rows", "exit", "connections"))
            and row["connections"] == JOBS, "wrong counters or connection count")
    requests = row["requests"]
    expected = [network.ROBOTS, "/", *[f"/p/{i}" for i in range(1, count)]]
    require(requests[:2] == expected[:2] and len(set(requests)) == len(requests)
            and set(requests) <= set(expected), "invalid requests")
    n = row["rows"]
    if block == "probe":
        fit = BUDGET // size
        require(case == "rolling64" and fit < count - 1 and row["exit"] == 2
                and row["error"] in {"spider: crawl failed (CrawlError.Limit)",
                                      "spider: crawl failed (CrawlError.Transport)"},
                "expected an over-budget failure")
        require(1 <= n <= fit + 1 and set(expected[:n+1]) <= set(requests)
                and len(requests) - 2 > fit and set(requests) <= set(expected[:2 + fit + JOBS]),
                "invalid partial crawl")
    else:
        require(row["exit"] == 0 and n == count and len(requests) == len(expected), "incomplete crawl")
        hits = row["quota_hits"]
        require(hits is None or type(hits) is int and hits >= 0, "bad throttle count")
        require(type(row["elapsed_ns"]) is int and 0 < row["elapsed_ns"] <= 60_000_000_000,
                "bad wall clock")
        if block == "timing":
            require(all(type(row[k]) is int and row[k] > 0 for k in CLOCKS)
                    and row["first_ns"] <= row["child_ns"] < row["last_ns"] <= row["elapsed_ns"],
                    "invalid output clock")
        else:
            s.memory(row, "https")
    ordered, semantic = expected_output(url, n)
    if case == "peer":
        order = row["order"]
        require(all(type(j) is int for j in order) and sorted(order) == list(range(n))
                and order[0] == 0, "invalid completion order")
        ordered = peer_digest(url, order)
    require(row["semantic_sha256"] == semantic and row["output_sha256"] == ordered,
            "incorrect headings or output bytes")


def metrics(row):
    # Omit startup and the first child from the inter-output rate.
    return dict(first_ms=row["first_ns"] / 1e6, child_ms=row["child_ns"] / 1e6,
                wall_ms=row["elapsed_ns"] / 1e6, cpu_ms=row["cpu_us"] / 1000,
                wall_pps=row["rows"] * 1e9 / row["elapsed_ns"],
                steady_pps=(row["rows"] - 2) * 1e9 / (row["last_ns"] - row["child_ns"]))


def summary(rows, size):
    result, rounds = {}, {}
    for case in cases(size):
        trials = [r for r in rows if r["case"] == case and r["block"] == "timing"]
        runs = rounds[case] = [metrics(r) for r in trials]
        stats = result[case] = {k: round(median(run[k] for run in runs), 4) for k in runs[0]}
        peaks = [s.memory(r, "https")[0] for r in rows if r["case"] == case and r["block"] == "memory"]
        stats["tree_pss_mib"] = round(median(peaks) / 1024, 4)
        hits = [r["quota_hits"] for r in trials]
        stats["quota_hits"] = None if None in hits else sum(hits)
    for case in cases(size)[:-1]:
        ratios = result[case]["over_peer"] = {}
        for key in ("wall_pps", "steady_pps"):
            values = [a[key] / b[key] for a, b in zip(rounds[case], rounds["peer"], strict=True)]
            ratios[key] = dict(median=round(median(values), 4), wins=sum(v > 1 for v in values),
                               rounds=len(values))
    return result


def verify(data):
    runtime = {"python", "linux", "machine", "aiohttp", "lxml"}
    require(set(data) == runtime | {"binaries", "spider", "groups", "config"}
            and all(isinstance(data[k], str) and data[k] for k in runtime), "missing runtime")
    require(data["config"] == config(), "inputs or settings changed")
    builds = data["binaries"]
    require(set(builds) == {"spider", "pool"} and len(set(builds.values())) == 2
            and all(re.fullmatch("[a-f0-9]{64}", v) for v in builds.values())
            and re.fullmatch(r"spider \d+\.\d+\.\d+", data["spider"]), "invalid builds")
    require(data["groups"].keys() == SIZES.keys(), "wrong workload coverage")
    total = 0
    for label, size in SIZES.items():
        group = data["groups"][label]
        url = group["origin"]
        require(re.fullmatch(r"https://127\.0\.0\.1:[1-9][0-9]{0,4}", url)
                and int(url.rsplit(":", 1)[1]) <= 65535, "invalid origin")
        require(set(group) == {"origin", "fixture", "rows", "summary", "probe"}
                and group["fixture"] == fixture_id(fixture(size, CHILDREN + 1)), "wrong fixture")
        rows = group["rows"]
        for row, slot in zip(rows, plan(size), strict=True):
            check_row(row, url, size, slot)
            total += 1
        if "rolling64" not in cases(size):
            require(isinstance(group["probe"], dict), "missing over-budget probe")
            check_row(group["probe"], url, size, ("probe", 0, "rolling64"))
        else:
            require(group["probe"] is None, "unexpected probe")
        require(group["summary"] == summary(rows, size), "wrong summary")
    return total


def live(paths, smoke):
    data = dict(config=config(), binaries=s.hashes(paths), python=platform.python_version(),
                linux=platform.release(), machine=platform.machine(), aiohttp=version("aiohttp"),
                lxml=version("lxml"), groups={})
    with TemporaryDirectory() as folder:
        tls = network.certificate(Path(folder))
        ca = str(Path(folder) / "ca.pem")
        env = network.environment(CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca, SPIDER_POOL_MEMFD="0")
        data["spider"] = subprocess.check_output([paths["spider"], "--version"], env=env,
                                                 timeout=10, text=True).strip()
        for label, size in SIZES.items():
            print(f"Checking {label}", file=sys.stderr, flush=True)
            with network.origin("https", tls) as site:
                site.RequestHandlerClass = Handler
                site.bodies = fixture(size, CHILDREN + 1)
                rows = []
                for slot in plan(size):
                    if smoke and slot[1]:
                        continue
                    row = trial(site, slot, paths, env)
                    check_row(row, site.url, size, slot)
                    rows.append(row)
                if smoke:
                    break
                probe = None
                if "rolling64" not in cases(size):
                    slot = "probe", 0, "rolling64"
                    probe = trial(site, slot, paths, env)
                    check_row(probe, site.url, size, slot)
                data["groups"][label] = dict(origin=site.url, fixture=fixture_id(site.bodies),
                                             rows=rows, summary=summary(rows, size), probe=probe)
    require(data["binaries"] == s.hashes(paths) and data["config"] == config(), "inputs changed")
    return data


def table(data):
    lines = ["| Child | Client | First ms | Child ms | Wall ms | Pages/s | Steady/s | Peak PSS MiB | "
             "Wall vs. peer | Steady vs. peer |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for label, size in SIZES.items():
        group = data["groups"][label]
        for case in [*WINDOWS, "peer"]:
            if case not in cases(size):
                probe = group["probe"]
                lines.append(f"| {label} | {case} (exit 2, {probe['rows']} rows) | — | — | — | — | — | — | — | — |")
                continue
            stats = group["summary"][case]
            line = f"| {label} | {case} |"
            for k in ("first_ms", "child_ms", "wall_ms", "wall_pps", "steady_pps", "tree_pss_mib"):
                line += f" {stats[k]:.2f} |"
            for k in ("wall_pps", "steady_pps"):
                if case == "peer":
                    line += " — |"
                else:
                    ratio = stats["over_peer"][k]
                    line += f" {ratio['median']:.2f} ({ratio['wins']}/{ratio['rounds']}) |"
            lines.append(line)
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
            print("Checked four clients on 8 KiB pages with and without memory sampling")
            return
    print(f"Verified {verify(data)} complete crawls and one over-budget probe")
    if args.run:
        with args.run.open("x") as report:
            json.dump(data, report, separators=(",", ":"), allow_nan=False)
            report.write("\n")
    print(table(data))


if __name__ == "__main__":
    main()
