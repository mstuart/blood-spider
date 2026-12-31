"""Measure same-origin refill under sparse response delays. Local, fixed fixtures only."""

import json
import platform
import subprocess
import sys
import tempfile
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
from itertools import permutations
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns as clock
from time import sleep

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "benchmarks/bodies"))
from fixture import digest, documents, network, responses

PEER = ROOT / "benchmarks/field/peer_client.py"
JOBS, CHILDREN, WINDOW, SEED = 4, 64, 16, 2600


def profiles(scheme, https_window, rolling=False):
    if rolling:
        return {"window16": WINDOW, "rolling": WINDOW, "peer": None}
    if scheme == "https" and https_window == 64:
        return {"window16": 16, "window64": 64, "peer": None}
    return {"fixed": JOBS, "window": WINDOW, "peer": None}


def inputs():
    return {
        "peer": PEER,
        "fixture": ROOT / "benchmarks/bodies/fixture.py",
        "network": ROOT / "benchmarks/field/network.py",
        "server": ROOT / "pool/test.py",
    }


def hashes(paths):
    return {key: sha256(path.read_bytes()).hexdigest() for key, path in paths.items()}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def delays(round_id, profile):
    if profile == "uniform":
        return [9] * CHILDREN
    times = [99] * 4 + [3] * 60  # Also 576 ms of requested sleep.
    Random(SEED + round_id).shuffle(times)
    return times


def quota():
    f = Path("/sys/fs/cgroup/cpu.stat")
    if f.is_file():
        return int(
            dict(line.split() for line in f.read_text().splitlines()).get(
                "nr_throttled", 0
            )
        )


class Timed(network.Fixture):
    def respond(self, site, path):
        # Only the children sleep. Measure the interval from entering this
        # handler until each response is ready to write, excluding send time.
        if path not in site.wires:
            self.send_error(404)
            return
        if path in site.wait:
            with site.lock:
                start = clock()
                site.active += 1
                site.peak = max(site.active, site.peak)
            sleep(site.wait[path] / 1000)
            with site.lock:
                site.spans[path] = (start, clock())
                site.active -= 1
        self.wfile.write(site.wires[path])


def trial(site, env, case, times, binaries, width):
    with site.lock:
        site.clients, site.peak, site.spans = [], 0, {}
        site.wait = dict(zip(list(site.pages)[1:], times, strict=True))
    if case == "peer":
        command = [sys.executable, "-I", "-B", PEER, site.url, str(JOBS)]
    else:
        command = [
            binaries["spider"],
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
            str(width),
            "--delay-ms",
            "0",
            "--retries",
            "0",
        ]
        if case == "rolling":
            command.append("--rolling")
        if site.url.startswith("https:"):
            command.extend(["--https-pool", binaries["spider-pool"]])
    before = quota()
    begin = clock()
    proc = subprocess.run(
        command, env=env, capture_output=True, timeout=20, check=False
    )
    elapsed = clock() - begin
    hits = quota() - before if before is not None else None
    require(proc.returncode == 0, (case, proc.returncode, proc.stderr[:250]))
    with site.lock:
        paths = [path for path, _, _ in site.clients]
        connections = len({addr for _, addr, _ in site.clients})
        require(site.active == 0 and 0 < site.peak <= JOBS, ("concurrency", site.peak))
        require(0 < connections <= JOBS, ("connections", connections))
        spans = [site.spans[key] for key in site.wait]
    expected = [network.ROBOTS, *site.pages]
    require(
        paths[:2] == expected[:2] and Counter(paths) == Counter(expected),
        "request coverage or robots",
    )
    rows = [json.loads(s) for s in proc.stdout.splitlines()]
    expected_rows = [
        (site.url + path, f"Title {i}") for i, path in enumerate(site.pages)
    ]
    require(all(row["ok"] is True for row in rows), "rejected row")
    actual = [(row["source"], row["data"]["value"]) for row in rows]
    require(
        sorted(actual) == sorted(expected_rows), "missing, duplicate or incorrect field"
    )
    if case != "peer":
        network.verify(site, proc.stdout, paths, expected)
        for row in rows:
            (check,) = row["checks"]
            require(
                check["status"] == "ok"
                and check["confidence"] == 100
                and check["value"] == row["data"]["value"],
                "field verification",
            )
    first = min(a for a, _ in spans)
    span = max(b for _, b in spans) - first
    busy = sum(b - a for a, b in spans)
    # Keep the boundary fixed for every case, including wider experimental windows.
    crossed = sum(
        min(a for a, _ in spans[i:]) < max(b for _, b in spans[:i])
        for i in range(WINDOW, len(spans), WINDOW)
    )
    return {
        "case": case,
        "rows": len(rows),
        "requests": len(paths),
        "connections": connections,
        "concurrency": site.peak,
        "quota_hits": hits,
        "elapsed_ms": round(elapsed / 1e6, 3),
        "service_span_ms": round(span / 1e6, 3),
        "service_total_ms": round(busy / 1e6, 3),
        "busy_fraction": round(busy / (JOBS * span), 4),
        "crossed": crossed,
        "output_sha256": network.sha(proc.stdout),
        "spans_us": [[(a - first) // 1000, (b - first) // 1000] for a, b in spans],
    }


def summarize(samples, widths):
    summary = {}
    for case in widths:
        rows = [r for r in samples if r["case"] == case]
        summary[case] = {
            metric: median(r[metric] for r in rows)
            for metric in (
                "elapsed_ms",
                "service_span_ms",
                "service_total_ms",
                "busy_fraction",
                "crossed",
            )
        }
        if case != "peer":
            require(len({r["output_sha256"] for r in rows}) == 1, "Spider output drift")
    by_round = {(r["round"], r["case"]): r for r in samples}
    _, candidate, _ = widths
    for metric in ("elapsed_ms", "service_span_ms"):
        ratios = [
            r[metric] / by_round[r["round"], "peer"][metric]
            for r in samples
            if r["case"] == candidate
        ]
        summary[candidate + "_over_peer_" + metric] = round(median(ratios), 4)
    return summary


def measure(spider, pool, schemes, https_window, smoke, rolling):
    paths = {
        **inputs(),
        "spider": spider,
        "runner": Path(__file__),
    }
    if pool is not None:
        paths["spider-pool"] = pool
    report = {
        "sha256": hashes(paths),
        "python": platform.python_version(),
        "jobs": JOBS,
        "spider": subprocess.check_output([spider, "--version"], text=True).strip(),
        "aiohttp": version("aiohttp"),
        "lxml": version("lxml"),
        "smoke": smoke,
        "runs": {},
        "https_window": https_window,
        "rolling": rolling,
    }
    with tempfile.TemporaryDirectory() as folder:
        tls = network.certificate(Path(folder)) if "https" in schemes else None
        ca = str(Path(folder) / "ca.pem")
        env = network.environment(
            CURL_CA_BUNDLE=ca, SSL_CERT_FILE=ca, SPIDER_POOL_MEMFD="0"
        )
        for scheme in schemes:
            widths = profiles(scheme, https_window, rolling)
            orders = list(permutations(widths))
            n = CHILDREN
            if smoke:
                n = 17 if scheme == "http" or https_window == 64 else 2
            with network.origin(scheme, tls) as site:
                site.RequestHandlerClass = Timed
                site.pages = documents(n + 1, 0)
                site.wires = responses(site.pages)
                if smoke:
                    waits = [750] + [2] * 16 if n == 17 else [5, 5]
                    for case in orders[0]:
                        row = trial(site, env, case, waits, paths, widths[case])
                        report["runs"][f"{scheme}/{case}"] = row
                    continue
                for case in orders[0]:
                    trial(site, env, case, delays(-1, "uniform"), paths, widths[case])
                data = {
                    name: {"samples": [], "fixture": digest(site.pages)}
                    for name in ("uniform", "sparse")
                }
                for i, order in enumerate(orders):
                    for profile in list(data) if i % 2 == 0 else list(reversed(data)):
                        times = delays(i, profile)
                        for case in order:
                            row = trial(site, env, case, times, paths, widths[case])
                            data[profile]["samples"].append(
                                dict(round=i, delay_ms=times, **row)
                            )
                for name, group in data.items():
                    group["summary"] = summarize(group["samples"], widths)
                    report["runs"][f"{scheme}/{name}"] = group
    require(report["sha256"] == hashes(paths), "benchmark input changed")
    return report
