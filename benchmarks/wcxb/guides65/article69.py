"""Compare Spider 0.69 article modes and Trafilatura on all 775 known WCXB articles.

Run from the repository root. Pin --measure NEW --spider BIN --wcxb REPO to one
Linux CPU. Use --verify REPORT offline without the readers or corpus. The report
stores only changed rows, relative to published 0.68, the new default and the
archived Trafilatura rows respectively. All three workers run on every page.
"""

import argparse
import json
import os
import platform
import signal
import sys
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path("benchmarks/wcxb/guides65").resolve()))
import streams as s
from streams import batch, cohorts, digest, eff, require, score

READERS = (*s.MODES, "trafilatura")
ORDERS = tuple(names[i:] + names[:i] for names in (READERS, READERS[::-1]) for i in range(len(names)))
LIVE_PAIRS = (("resolve_streams", "default"), ("default", "trafilatura"), ("resolve_streams", "trafilatura"))


def identity(binary):
    require(set(binary) == {"version", "sha256"} and binary["version"] == "spider 0.69.0"
            and eff.ex.SHA.fullmatch(binary["sha256"]), "expected Spider 0.69.0")
    modules = (s, cohorts, cohorts.peer, cohorts.replay, batch, score, score.articles, eff)
    return dict(spider=binary, modes=s.MODES, wcxb=score.REV, archives=s.ARCHIVES, columns=score.COLUMNS,
                rounds=len(ORDERS), python="3.12.14", packages=cohorts.peer.PACKAGES,
                script_sha256=digest(Path(__file__).read_bytes()),
                sources={m.__name__: digest(Path(m.__file__).read_bytes()) for m in modules})


def schedule(keys):
    yield sorted(keys), READERS
    # Every reader occupies every position twice, and precedes each peer three times.
    for i, names in enumerate(ORDERS):
        yield sorted(keys, key=lambda k: digest(f"article69/{i}/{k}".encode())), names


def check_change(name, before, after):
    require(after[-2:] != before[-2:], "redundant change or inconsistent counts")
    if name == "resolve_streams":
        require(before[-2] == "abstain", "retry changed a non-abstention")


def observe(workers, frames, refs, baseline, archived, run_pass=batch.run_pass):
    changes, passes, warm = {}, [], {}
    sources = dict(default=baseline, trafilatura=archived)
    for i, (order, names) in enumerate(schedule(frames)):
        observations = []
        for name in names:
            proc = workers[name]
            spider = name in s.MODES
            ns, kib, out = run_pass(proc, "article" if spider else name, order, frames)
            require(out.keys() == frames.keys(), "missing or unexpected reply")
            stamps = {}
            if not i:
                changes[name] = {}
                proc.expected_exit = int(spider and any(status != "ok" for _, status in out.values()))
            for key, reply in out.items():
                text, status = cohorts.peer.normalized("spider" if spider else name, *reply)
                if status == "ok" and not text.strip():
                    status = "empty"
                stamps[key] = [status, digest(text.encode())]
                if not i:
                    row = score.count(refs[key], text, status)
                    if row != sources[name][key]:
                        check_change(name, sources[name][key], row)
                        changes[name][key] = row
            del out
            if not i and name == "default":
                sources["resolve_streams"] = baseline | changes[name]
            require(stamps == warm.setdefault(name, stamps), f"{name} output drift")
            observations.append([name, ns if i else None, kib, eff.commitment(order, stamps)])
            print(f"Completed pass {i} for {name}", file=sys.stderr, flush=True)
        passes.append(observations)
    return changes, passes


def measure(binary, repo, fixtures, baseline, archived):
    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    cpu = next(iter(os.sched_getaffinity(0)))
    info = identity(score.articles.binary_info(binary))
    require(sys.implementation.name == "cpython" and platform.python_version() == info["python"]
            and all(version(k) == v for k, v in info["packages"].items()), "wrong Python or article dependencies")
    frames, refs = s.inputs(repo, fixtures)
    commands = {name: [binary, *flags] for name, flags in s.MODES.items()}
    commands["trafilatura"] = [sys.executable, "-IB", batch.__file__, "--peer"]
    with ExitStack() as stack:
        old = signal.signal(signal.SIGALRM, eff.expired)
        stack.callback(signal.signal, signal.SIGALRM, old)
        workers = {name: stack.enter_context(eff.worker(cmd)) for name, cmd in commands.items()}
        changes, passes = observe(workers, frames, refs, baseline, archived)
    require(identity(score.articles.binary_info(binary)) == info and os.sched_getaffinity(0) == {cpu},
            "reader, script or CPU changed")
    return dict(identity=info, system=platform.platform(), cpu=cpu, changes=changes, passes=passes)


def reconstruct(changes, pages, baseline, archived):
    require(set(changes) == set(READERS), "missing or unexpected reader")
    rows = dict(previous=baseline)
    sources = dict(default=baseline, trafilatura=archived)
    for name in READERS:
        source = sources[name]
        for k, row in changes[name].items():
            require(k in source, "unexpected page")
            check_change(name, source[k], row)
            require(row[-2] in ("ok", "abstain", "empty", "error"), "invalid batch status")
            # The shared CLI validator calls a batch error 'exit 2'.
            check = [*row[:-2], "exit 2", row[-1]] if row[-2] == "error" else row
            cohorts.replay.validate_row(check, pages[k], archived[k])
        rows[name] = source | changes[name]
        if name == "default":
            sources["resolve_streams"] = rows[name]
    return rows


def scores(keys, rows):
    result = s.scores(keys, rows)
    # Reuse the exact per-page comparisons with each reference in the default slot.
    paired = {}
    for a, b in (("default", "previous"), *LIVE_PAIRS):
        comparison = s.scores(keys, dict(default=rows[b], resolve_streams=rows[a]))
        paired[f"{a}_minus_{b}"] = comparison["resolve_minus_default"]
    return dict(pages=len(keys), readers=result["readers"], paired=paired)


def timing(passes, rows):
    samples = {name: [] for name in READERS}
    stamps = {name: {k: r[-2:] for k, r in rows[name].items()} for name in READERS}
    keys = rows["default"]
    for i, ((order, names), group) in enumerate(zip(schedule(keys), passes, strict=True)):
        for expected, (name, ns, kib, sha) in zip(names, group, strict=True):
            require(name == expected and sha == eff.commitment(order, stamps[name]), "reader or output drift")
            require(type(kib) is int and kib > 0, "invalid retained PSS")
            if i:
                require(type(ns) is int and ns > 0, "invalid elapsed time")
                samples[name].append((ns, kib))
            else:
                require(ns is None, "timed warmup")
    workers, paired = {}, {}
    for name, values in samples.items():
        ns, kib = zip(*values)
        workers[name] = dict(median_wall_ns=median(ns), pages_s=len(keys)*1e9/median(ns),
                             retained_pss_kib=median(kib))
    for a, b in LIVE_PAIRS:
        ratios = [x[0] / y[0] for x, y in zip(samples[a], samples[b], strict=True)]
        paired[f"{a}_over_{b}"] = dict(median_wall_ratio=median(ratios), faster_rounds=sum(r < 1 for r in ratios))
    return dict(workers=workers, paired=paired)


def summarize(report, fixtures, baseline, archived):
    require(set(report) == {"identity", "system", "cpu", "changes", "passes"}
            and eff.ex.commitment(report["identity"]) == eff.ex.commitment(identity(report["identity"]["spider"]))
            and report["system"].startswith("Linux-") and type(report["cpu"]) is int and report["cpu"] >= 0,
            "unexpected protocol or environment")
    pages = {k: v for group in fixtures.values() for k, v in group.items()}
    rows = reconstruct(report["changes"], pages, baseline, archived)
    return dict(groups={name: scores(keys, rows) for name, keys in fixtures.items()},
                pooled=scores(pages, rows), changed={name: len(v) for name, v in report["changes"].items()},
                timing=timing(report["passes"], rows), observations_sha256=eff.ex.commitment(report))


def verify(path, sources):
    report = cohorts.read(path)
    saved = report.pop("summary")
    summary = summarize(report, *sources)
    require(eff.ex.commitment(summary) == eff.ex.commitment(saved), "summary drift")
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--measure", type=Path)
    action.add_argument("--verify", type=Path)
    cli.add_argument("--spider", type=Path)
    cli.add_argument("--wcxb", type=Path)
    args = cli.parse_args()
    if any(bool(arg) != bool(args.measure) for arg in (args.spider, args.wcxb)):
        cli.error("provide --spider and --wcxb only for --measure")
    if args.measure and args.measure.exists():
        cli.error("use a new report path")
    sources = s.archive()
    if args.measure:
        report = measure(args.spider.resolve(strict=True), args.wcxb, *sources)
        summary = summarize(report, *sources)
        with args.measure.open("x") as stream:
            print(json.dumps(dict(report, summary=summary), separators=(",", ":")), file=stream)
    else:
        summary = verify(args.verify, sources)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
