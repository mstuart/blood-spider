"""Replay Spider 0.70 and Trafilatura on 775 known articles, using the 0.69 protocol.

From the repository root supply --sha256 BUILD_SHA256 for both actions.
Pin --measure NEW --spider BIN --wcxb REPO to one Linux CPU. Use --verify REPORT
offline. The report stores default and peer changes relative to 0.69, and retry
changes relative to the current default. Scores compare like modes across releases.
"""

import argparse
import json
import os
import platform
import signal
import sys
from collections import defaultdict
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path("benchmarks/wcxb/guides65").resolve()))
import article69 as a
import article69_intervals as analysis
import stream_intervals
from streams import batch, cohorts, digest, eff, require, score

REFERENCE = "de5c6abd06b2cf4d5585098e34f6af954d167510a4aed941bee370bef0505d35"
PAIRS = (*a.LIVE_PAIRS, *((name, "previous_" + name) for name in a.READERS))
commit = eff.ex.commitment


def archive():
    raw = (a.s.HERE / "article69.json").read_bytes()
    require(digest(raw) == REFERENCE, "published 0.69 report changed")
    report = json.loads(raw, object_pairs_hook=eff.ex.unique)
    saved = report.pop("summary")
    fixtures, baseline, peer = a.s.archive()
    require(commit(a.summarize(report, fixtures, baseline, peer)) == commit(saved), "0.69 summary drift")
    pages = {k: v for group in fixtures.values() for k, v in group.items()}
    rows = a.reconstruct(report["changes"], pages, baseline, peer)
    return fixtures, {name: rows[name] for name in a.READERS}, report["identity"]["spider"]


def identity(previous, sha256):
    require(eff.ex.SHA.fullmatch(sha256), "invalid build digest")
    info = a.identity(previous)
    info["sources"]["article69"] = info["script_sha256"]
    for module in (analysis, stream_intervals):
        info["sources"][module.__name__] = digest(Path(module.__file__).read_bytes())
    info.update(previous=previous, reference_sha256=REFERENCE,
                spider=dict(version="spider 0.70.0", sha256=sha256),
                script_sha256=digest(Path(__file__).read_bytes()))
    return info


def measure(binary, repo, fixtures, prior, previous, sha256):
    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    cpu = next(iter(os.sched_getaffinity(0)))
    info = identity(previous, sha256)
    require(score.articles.binary_info(binary) == info["spider"], "wrong Spider version or digest")
    require(sys.implementation.name == "cpython" and platform.python_version() == info["python"]
            and all(version(k) == v for k, v in info["packages"].items()), "wrong Python or article dependencies")
    frames, refs = a.s.inputs(repo, fixtures)
    commands = {name: [binary, *flags] for name, flags in a.s.MODES.items()}
    commands["trafilatura"] = [sys.executable, "-IB", batch.__file__, "--peer"]
    with ExitStack() as stack:
        old = signal.signal(signal.SIGALRM, eff.expired)
        stack.callback(signal.signal, signal.SIGALRM, old)
        workers = {name: stack.enter_context(eff.worker(cmd)) for name, cmd in commands.items()}
        changes, passes = a.observe(workers, frames, refs, prior["default"], prior["trafilatura"])
    require(score.articles.binary_info(binary) == info["spider"] and identity(previous, sha256) == info
            and os.sched_getaffinity(0) == {cpu}, "reader, script or CPU changed")
    return dict(identity=info, system=platform.platform(), cpu=cpu, changes=changes, passes=passes)


def scores(pages, rows, draws=analysis.DRAWS):
    sites = defaultdict(list)
    for key, fixture in pages.items():
        sites[fixture[0]].append(key)
    readers = a.s.scores(pages, rows)["readers"]
    paired = {}
    for left, right in PAIRS:
        x, y = rows[left], rows[right]
        comparison = a.s.scores(pages, dict(default=y, resolve_streams=x))["resolve_minus_default"]
        comparison.update(changed_hash=sum(x[k][-1] != y[k][-1] for k in pages),
                          changed_status=sum(x[k][-2] != y[k][-2] for k in pages),
                          changed_counts=sum(x[k][:-2] != y[k][:-2] for k in pages))
        # Same paired site bootstrap as article69_intervals, with a separate
        # 0.69 reference per mode. Equal pairs have a point interval.
        def delta(k, start):
            return float(cohorts.outcome(x[k][start:]) - cohorts.outcome(y[k][start:]))

        clusters = [(len(keys), sum(delta(k, 0) for k in keys), sum(delta(k, 3) for k in keys))
                    for _, keys in sorted(sites.items())]
        comparison["interval_95"] = (stream_intervals.interval(clusters, draws)
                                     if comparison["changed_counts"] else dict(word=[0, 0], four=[0, 0]))
        paired[f"{left}_minus_{right}"] = comparison
    return dict(pages=len(pages), sites=len(sites), readers=readers, paired=paired)


def summarize(report, fixtures, prior, previous, sha256):
    require(set(report) == {"identity", "system", "cpu", "changes", "passes"}
            and commit(report["identity"]) == commit(identity(previous, sha256))
            and report["system"].startswith("Linux-") and type(report["cpu"]) is int and report["cpu"] >= 0,
            "unexpected protocol, build or environment")
    pages = {k: v for group in fixtures.values() for k, v in group.items()}
    rows = a.reconstruct(report["changes"], pages, prior["default"], prior["trafilatura"])
    del rows["previous"]
    rows.update({"previous_" + name: prior[name] for name in a.READERS})
    for key, row in rows["resolve_streams"].items():
        before = prior["resolve_streams"][key]
        require(row[-2:] != before[-2:] or row == before, "same retry output with inconsistent counts")
    timing = a.timing(report["passes"], rows)
    return dict(groups={name: scores(group, rows) for name, group in fixtures.items()},
                pooled=scores(pages, rows), draws=analysis.DRAWS, seed=6800,
                timing=timing, observations_sha256=commit(report))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--measure", type=Path)
    action.add_argument("--verify", type=Path)
    cli.add_argument("--spider", type=Path)
    cli.add_argument("--wcxb", type=Path)
    cli.add_argument("--sha256", required=True)
    args = cli.parse_args()
    if any(bool(arg) != bool(args.measure) for arg in (args.spider, args.wcxb)):
        cli.error("provide --spider and --wcxb only for --measure")
    if args.measure and args.measure.exists():
        cli.error("use a new report path")
    sources = (*archive(), args.sha256)
    if args.measure:
        report = measure(args.spider.resolve(strict=True), args.wcxb, *sources)
        summary = summarize(report, *sources)
        with args.measure.open("x") as out:
            print(json.dumps(dict(report, summary=summary), separators=(",", ":")), file=out)
    else:
        report = cohorts.read(args.verify)
        saved = report.pop("summary")
        summary = summarize(report, *sources)
        require(commit(saved) == commit(summary), "summary drift")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
