"""Compare warm --resolve-streams and Trafilatura workers on all 775 known articles.

From the repository root, use --reference streams.json with --verify REPORT or
--measure NEW --spider BIN --wcxb REPO. Pin measurements to one Linux CPU.
"""

import argparse
import json
import os
import platform
import signal
import sys
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import streams as s
from streams import batch, digest, eff, require, score
from wcxb.mixed_sites import compare

PACKAGES = s.cohorts.peer.PACKAGES


def reference(path):
    raw = path.read_bytes()
    data = json.loads(raw, object_pairs_hook=eff.ex.unique)
    saved = data.pop("summary")
    fixtures, baseline, archived = s.archive()
    expected = s.summarize(data, fixtures, baseline, archived)
    require(eff.ex.commitment(saved) == eff.ex.commitment(expected), "invalid streams report")
    info = dict(spider=data["identity"]["spider"], flags=s.MODES["resolve_streams"],
                reference_sha256=digest(raw), script_sha256=digest(Path(__file__).read_bytes()),
                python="3.12.14", packages=PACKAGES, rounds=eff.ROUNDS, wcxb=score.REV)
    return info, fixtures, dict(spider=baseline | data["changes"], trafilatura=archived)


def observe(workers, frames, refs, rows):
    passes = []
    for i, (order, pair) in enumerate(eff.schedule(sorted(frames))):
        observations = []
        for name in pair:
            proc = workers[name]
            ns, kib, out = batch.run_pass(proc, "article" if name == "spider" else name, order, frames)
            stamps = {}
            for key, reply in out.items():
                text, status = s.cohorts.peer.normalized(name, *reply)
                if not i:
                    require(score.count(refs[key], text, status) == rows[name][key], f"{name} counts or output drift")
                stamps[key] = [status, digest(text.encode())]
            require(stamps == {k: row[-2:] for k, row in rows[name].items()}, f"{name} output drift")
            proc.expected_exit = int(name == "spider" and any(v[0] != "ok" for v in stamps.values()))
            observations.append([name, ns if i else None, kib, eff.commitment(order, stamps)])
            del out
        passes.append(observations)
        print("Completed pair", i, file=sys.stderr, flush=True)
    return passes


def measure(binary, repo, info, fixtures, rows):
    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    cpu = next(iter(os.sched_getaffinity(0)))
    require(platform.python_version() == info["python"] and all(version(k) == v for k, v in PACKAGES.items()),
            "use CPython 3.12.14 and the pinned article dependencies")
    require(score.articles.binary_info(binary) == info["spider"], "wrong research build")
    frames, refs = s.inputs(repo, fixtures)
    old = signal.signal(signal.SIGALRM, eff.expired)
    try:
        with (eff.worker([binary, *info["flags"]]) as spider,
              eff.worker([sys.executable, "-IB", batch.__file__, "--peer"]) as peer):
            passes = observe(dict(spider=spider, trafilatura=peer), frames, refs, rows)
    finally:
        signal.signal(signal.SIGALRM, old)
    require(score.articles.binary_info(binary) == info["spider"] and os.sched_getaffinity(0) == {cpu},
            "binary or CPU changed")
    return dict(identity=info, system=platform.platform(), cpu=cpu, passes=passes)


def scores(keys, rows):
    # Put the peer in the baseline slot for equal-page word and four-token differences.
    result = s.scores(keys, dict(default=rows["trafilatura"], resolve_streams=rows["spider"]))
    readers = result["readers"]
    return dict(pages=len(keys), readers=dict(spider=readers["resolve_streams"], trafilatura=readers["default"]),
                spider_minus_trafilatura=result["resolve_minus_default"])


def summarize(report, info, fixtures, rows):
    require(set(report) == {"identity", "system", "cpu", "passes"} and
            eff.ex.commitment(report["identity"]) == eff.ex.commitment(info) and
            report["system"].startswith("Linux-") and type(report["cpu"]) is int and report["cpu"] >= 0,
            "unexpected environment or reference")
    # The shared timing validator expects token totals, word and four hits, status and digest.
    compact = {name: {k: [v[0]+v[1], v[0], v[3], *v[-2:]] for k, v in values.items()}
               for name, values in rows.items()}
    keys = sorted(rows["spider"])
    return dict(groups={name: scores(group, rows) for name, group in fixtures.items()},
                pooled=scores(keys, rows), timing=compare.timing(compact, report["passes"], keys),
                observations_sha256=eff.ex.commitment(report))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--measure", type=Path)
    mode.add_argument("--verify", type=Path)
    cli.add_argument("--reference", type=Path, required=True)
    cli.add_argument("--spider", type=Path)
    cli.add_argument("--wcxb", type=Path)
    args = cli.parse_args()
    if any(bool(arg) != bool(args.measure) for arg in (args.spider, args.wcxb)):
        cli.error("provide --spider and --wcxb only for --measure")
    if args.measure and args.measure.exists():
        cli.error("use a new report path")
    sources = reference(args.reference)
    if args.measure:
        report = measure(args.spider.resolve(strict=True), args.wcxb, *sources)
        info = sources[0]
        require(digest(args.reference.read_bytes()) == info["reference_sha256"]
                and digest(Path(__file__).read_bytes()) == info["script_sha256"], "reference or script changed")
        summary = summarize(report, *sources)
        compare.save(args.measure, dict(report, summary=summary))
    else:
        report = s.cohorts.read(args.verify)
        saved = report.pop("summary")
        summary = summarize(report, *sources)
        require(eff.ex.commitment(summary) == eff.ex.commitment(saved), "summary drift")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
