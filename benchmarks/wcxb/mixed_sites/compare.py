"""Freeze, measure or independently recompute a mixed-site WCXB comparison."""

import json
import sys

FRAME = 4 * 1024**2


def serve():
    """Worker has no access to scores or labels. Only reader failures become error replies."""
    from trafilatura import extract

    while raw := sys.stdin.buffer.readline(FRAME + 2):
        if len(raw) > FRAME + 1 or not raw.endswith(b"\n"):
            raise ValueError("invalid frame")
        html = json.loads(raw)
        try:
            text = extract(html, include_comments=False, output_format="markdown") or ""
        except (MemoryError, OSError, ImportError):
            raise
        except Exception:
            reply = {"ok": False, "error": "extract"}
        else:
            reply = {"ok": bool(text), "markdown": text}
            del text
        del raw, html
        sys.stdout.buffer.write(json.dumps(reply, ensure_ascii=False, separators=(",", ":")).encode() + b"\n")
        del reply
        sys.stdout.buffer.flush()


if __name__ == "__main__" and sys.argv[1:] == ["--peer"]:
    serve()
    sys.exit()


import argparse
import os
import platform
import signal
import subprocess
from collections import Counter, defaultdict
from fractions import Fraction
from importlib.metadata import version
from math import fsum
from pathlib import Path
from random import Random
from statistics import mean, median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
sys.path.insert(0, str(BENCH))
from webmain.run import counts, digest, engine, f1, require
from regions import efficiency as eff
from regions.efficiency import READERS, schedule, commitment, ex

BINARY = "1d0aade0e88b495b36df3259375205a02da0dfe3aeee2b98737af2d400364a91"
FLAGS = ["batch", "markdown", "--focus", "--large-file"]
SEED, DRAWS = 6600, 10000
SOURCES = ("wcxb/mixed_sites/compare.py", "wcxb/mixed_sites/screen.py", "wcxb/mixed_sites/PROTOCOL.md",
           "publishers/screen.py", "technical/overlap.py", "ispras/screen.py", "wcxb/source.py",
           "webmain/select_pages.py", "reserved/preselect.py", "wcxb/audit.py", "regions/screen.py",
           "regions/efficiency.py", "regions/experiment.py", "webmain/run.py",
           "daniel/audit_sites.py", "articles/requirements.txt")
PACKAGES = dict(line.split("==") for line in (BENCH / SOURCES[-1]).read_text().splitlines())
PACKAGES.update({"markdown-it-py": "4.0.0", "mdurl": "0.1.2"})


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=ex.unique)


def protocol(manifest):
    return dict(manifest_sha256=digest(manifest.read_bytes()), binary_sha256=BINARY,
                spider="spider 0.66.0", flags=FLAGS, python="3.12.14", packages=PACKAGES,
                trafilatura=dict(output_format="markdown", include_comments=False),
                sources={name: digest((BENCH / name).read_bytes()) for name in SOURCES},
                primary="equal-site mean word F1, Spider minus Trafilatura",
                bootstrap=dict(seed=SEED, draws=DRAWS, indices=[249, 9749]),
                rounds=eff.ROUNDS, frame_bytes=FRAME, columns=["tokens", "word_hits", "four_hits", "status", "sha256"])


def frames(inputs, cohort):
    requests, references = {}, {}
    for key, html, gold in inputs:
        require(key in cohort and key not in requests, "unexpected or duplicate input")
        require(digest(html) == cohort[key][1] and len(gold) == cohort[key][5], "input drift")
        raw = json.dumps(html, ensure_ascii=False).encode()
        require(len(raw) <= FRAME, "oversized request")
        requests[key] = raw + b"\n"
        references[key] = gold
    require(requests.keys() == cohort.keys(), "missing input")
    return requests, references


def decode(raw):
    require(len(raw) <= eff.REPLY and raw.endswith(b"\n"), "oversized or truncated reply")
    row = json.loads(raw.decode(), object_pairs_hook=ex.unique)
    if set(row) == {"ok", "error"}:
        require(row["ok"] is False and isinstance(row["error"], str) and row["error"], "invalid error")
        return "error", ""
    require(set(row) == {"ok", "markdown"} and isinstance(row["markdown"], str)
            and row["ok"] is bool(row["markdown"]), "invalid Markdown reply")
    text = row["markdown"]
    return ("ok", text) if text else ("empty", "")


def run_pass(proc, keys, requests):
    elapsed, outputs = 0, {}
    for key in keys:
        frame = requests[key]
        signal.alarm(ex.TIMEOUT)
        try:
            start = perf_counter_ns()
            proc.stdin.write(frame)
            proc.stdin.flush()
            raw = proc.stdout.readline(eff.REPLY + 1)
            elapsed += perf_counter_ns() - start
        finally:
            signal.alarm(0)
        outputs[key] = decode(raw)
    return elapsed, eff.pss(proc.pid), outputs


def measure(binary, repo, data, plan):
    from wcxb.mixed_sites import screen

    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    require(platform.python_version() == plan["python"], "wrong Linux or Python")
    for package, pin in PACKAGES.items():
        require(version(package) == pin, f"expected {package}=={pin}")
    require(subprocess.check_output([binary, "--version"], text=True, timeout=10).strip() == plan["spider"],
            "wrong Spider release")
    cohort = data["retained"]
    requests, refs = frames(screen.inputs(repo, data), cohort)
    keys, rows, passes = sorted(cohort), {}, []
    md = engine()
    old = signal.signal(signal.SIGALRM, eff.expired)
    try:
        with (eff.worker([binary, *FLAGS]) as spider,
              eff.worker([sys.executable, "-IB", __file__, "--peer"]) as peer):
            workers = dict(spider=spider, trafilatura=peer)
            for i, (order, pair) in enumerate(schedule(keys)):
                observations = []
                for name in pair:
                    proc = workers[name]
                    ns, kib, out = run_pass(proc, order, requests)
                    stamps = {k: [status, digest(text)] for k, (status, text) in out.items()}
                    if not i:
                        proc.expected_exit = int(name == "spider" and any(s != "ok" for s, _ in out.values()))
                        rows[name] = {k: counts(refs[k], text, status, md if text else None)
                                      for k, (status, text) in out.items()}
                    require(stamps == {k: r[3:] for k, r in rows[name].items()}, "reader output drift")
                    observations.append([name, ns if i else None, kib, commitment(order, stamps)])
                    del out
                    print(f"Completed pass {i} for {name}", file=sys.stderr, flush=True)
                passes.append(observations)
    finally:
        signal.signal(signal.SIGALRM, old)
    require(digest(binary.read_bytes()) == BINARY, "binary changed")
    return dict(platform=platform.platform(), cpus=sorted(os.sched_getaffinity(0)), rows=rows, passes=passes)


def validate(rows, cohort):
    require(set(rows) == set(READERS), "wrong readers")
    for results in rows.values():
        require(results.keys() == cohort.keys(), "wrong membership")
        for key, row in results.items():
            length, hit, quad, status, sha = row
            require(all(type(n) is int and n >= 0 for n in row[:3]), "bad count")
            require(hit <= min(length, cohort[key][5]) and quad <= max(0, hit - 3), "impossible overlap")
            require(status in ("ok", "error", "empty") and ex.SHA.fullmatch(sha), "invalid result")
            require((status == "ok" and sha != digest("")) or
                    (status != "ok" and length == 0 and sha == digest("")), "inconsistent status")


def site_means(scores, cohort):
    sites = defaultdict(list)
    for k, value in scores.items():
        sites[cohort[k][0]].append(value)
    return {site: mean(values) for site, values in sites.items()}


def interval(deltas):
    rng = Random(SEED)
    points = [deltas[site] for site in sorted(deltas)]
    n = len(points)
    sample = sorted(fsum(rng.choices(points, k=n)) / n for _ in range(DRAWS))
    return [sample[249], sample[9749]]


def scores(rows, cohort, keys, primary=False):
    readers, word, sites = {}, {}, {}
    for name in READERS:
        values = rows[name]
        statuses = Counter(values[k][3] for k in keys)
        item = dict(statuses={s: statuses[s] for s in ("ok", "empty", "error")},
                    zero_tokens=sum(values[k][0] == 0 for k in keys))
        for metric, n in (("word", 1), ("four", 4)):
            pages = {k: f1(values[k], cohort[k][5], n) for k in keys}
            grouped = site_means(pages, cohort)
            item[metric] = dict(site_f1=mean(grouped.values()), page_f1=mean(pages.values()))
            if n == 1:
                sites[name] = grouped
        word[name] = {k: Fraction(2 * values[k][1], values[k][0] + cohort[k][5]) for k in keys}
        readers[name] = item
    delta = {s: value - sites["trafilatura"][s] for s, value in sites["spider"].items()}
    changes = [word["spider"][k] - word["trafilatura"][k] for k in keys]
    paired = dict(wins=sum(d > 0 for d in changes), losses=sum(d < 0 for d in changes),
                  ties=changes.count(0), site_difference=mean(delta.values()),
                  page_difference=float(mean(changes)))
    if primary:
        paired["site_interval_95"] = interval(delta)
    return dict(pages=len(keys), sites=len(delta), readers=readers, word=paired)


def timing(rows, passes, keys):
    times, memory = ({r: [] for r in READERS}, {r: [] for r in READERS})
    stamps = {r: {k: row[3:] for k, row in values.items()} for r, values in rows.items()}
    for i, ((order, pair), observations) in enumerate(zip(schedule(keys), passes, strict=True)):
        for name, (reader, ns, kib, sha) in zip(pair, observations, strict=True):
            require(reader == name and sha == commitment(order, stamps[name]), "reader or output drift")
            require(type(kib) is int and kib > 0, "invalid retained PSS")
            if i == 0:
                require(ns is None, "timed warmup")
                continue
            require(type(ns) is int and ns > 0, "invalid elapsed time")
            times[name].append(ns)
            memory[name].append(kib)
    ratios = [b / a for a, b in zip(times["spider"], times["trafilatura"], strict=True)]
    readers = {r: dict(median_wall_ns=median(times[r]), pages_s=len(keys)*1e9/median(times[r]),
                       median_retained_pss_kib=median(memory[r])) for r in READERS}
    return dict(readers=readers, median_paired_trafilatura_ns_over_spider_ns=median(ratios),
                spider_faster_rounds=sum(r > 1 for r in ratios))


def summarize(report, cohort, freeze_sha):
    require(set(report) == {"platform", "cpus", "freeze_sha256", "rows", "passes"}
            and report["freeze_sha256"] == freeze_sha and report["platform"].startswith("Linux-"),
            "wrong report or freeze")
    cpus = report["cpus"]
    require(len(cpus) == 1 and type(cpus[0]) is int and cpus[0] >= 0, "invalid CPUs")
    rows, keys = report["rows"], sorted(cohort)
    validate(rows, cohort)
    types = defaultdict(list)
    for key in keys:
        types[cohort[key][6]].append(key)
    return dict(**scores(rows, cohort, keys, True),
                by_page_type={kind: scores(rows, cohort, group) for kind, group in sorted(types.items())},
                timing=timing(rows, report["passes"], keys), observations_sha256=ex.commitment(report))


def save(path, data):
    with path.open("x") as f:
        print(json.dumps(data, indent=2), file=f)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    for name in ("freeze", "measure", "verify"):
        mode.add_argument("--" + name, type=Path)
    cli.add_argument("--manifest", type=Path, required=True)
    for name in ("plan", "wcxb", "spider"):
        cli.add_argument("--" + name, type=Path)
    args = cli.parse_args()
    if (bool(args.plan) == bool(args.freeze) or bool(args.verify) == bool(args.spider)
            or bool(args.measure) != bool(args.wcxb)):
        cli.error("--freeze needs --spider, --measure needs --plan --spider --wcxb, --verify needs --plan")
    if args.measure and args.measure.exists():
        cli.error("use a new report path")
    plan = protocol(args.manifest)
    data = read(args.manifest)
    require(data["retained"] and data["commitment"] == ex.commitment(data["retained"])
            and data["protocol"] == plan["sources"]["wcxb/mixed_sites/PROTOCOL.md"]
            and data["audit"] == plan["sources"]["wcxb/mixed_sites/screen.py"]
            and data["prior_screen"] == plan["sources"]["regions/screen.py"]
            and data["sites"] == len({r[0] for r in data["retained"].values()})
            and not data["retained"].keys() & data["excluded"].keys()
            and len(data["retained"]) + len(data["excluded"]) == data["candidates"] == 458,
            "invalid manifest or audit drift")
    for row in data["retained"].values():
        require(len(row) == 8 and all(ex.SHA.fullmatch(v) for v in row[:5])
                and type(row[5]) is int and row[5] >= 36 and isinstance(row[6], str) and row[6]
                and type(row[7]) is int and row[7] > 0, "invalid manifest row")
    if args.spider:
        require(digest(args.spider.read_bytes()) == BINARY, "wrong executable digest")
    if args.freeze:
        save(args.freeze, plan)
        print(digest(args.freeze.read_bytes()))
        return
    require(ex.commitment(read(args.plan)) == ex.commitment(plan), "protocol, manifest or sources changed")
    sha = digest(args.plan.read_bytes())
    if args.measure:
        report = measure(args.spider.resolve(strict=True), args.wcxb, data, plan)
        report["freeze_sha256"] = sha
        require(protocol(args.manifest) == plan and digest(args.plan.read_bytes()) == sha, "protocol changed")
    else:
        report = read(args.verify)
        saved = report.pop("summary")
    summary = summarize(report, data["retained"], sha)
    if args.measure:
        save(args.measure, dict(report, summary=summary))
    else:
        require(ex.commitment(summary) == ex.commitment(saved), "summary drift")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
