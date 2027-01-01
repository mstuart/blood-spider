"""Compare two article modes of one research build on 775 known WCXB articles.

From the repository root, pin to one Linux CPU for --measure NEW --spider BIN
--wcxb REPO. Use --verify NEW offline. Trafilatura scores are archival only.
"""

import argparse
import json
import os
import platform
import signal
import sys
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from statistics import median

HERE = Path("benchmarks/wcxb/guides65").resolve()
sys.path.insert(0, str(HERE))
import cohorts
from replay import batch, digest, first, require, score

eff = batch.eff
MODES = {"default": ["batch", "article"], "resolve_streams": ["batch", "article", "--resolve-streams"]}
ARCHIVES = {
    "peer68.json": "20bfe1098771783b4d327d95d321e28e948fe63608e6bd3e567813f30f66a43f",
    "../readers64/results68.json": "fa68b6f2dd1ae22751320c32842e87513a9b43328102bdfb4aa9f81e25c0cb3d",
}


def archive():
    saved = []
    for name, pin in ARCHIVES.items():
        raw = (HERE / name).read_bytes()
        require(digest(raw) == pin, "published 0.68 report changed")
        saved.append(json.loads(raw, object_pairs_hook=eff.ex.unique))
    peer, article = saved
    require(peer["spider"] == article["spider"], "different archived binaries")
    fixtures = {name: pages for name, (pages, _, _) in cohorts.replay.cohorts().items()}
    labels = score.archived()["snippet_totals"]
    fixtures["replay150"] = {k: [*v, *label] for (k, v), label in zip(score.manifest().items(), labels, strict=True)}
    baseline, archived = {}, {}
    for name, pages in fixtures.items():
        group = article if name == "replay150" else peer["groups"][name]
        require(group["ids"] == list(pages) and not baseline.keys() & pages.keys(), "article membership drift")
        rows = group["rows"]
        baseline.update(zip(pages, rows["article" if name == "replay150" else "spider"], strict=True))
        archived.update(zip(pages, rows["trafilatura"], strict=True))
    require(len(baseline) == 775, "incomplete article set")
    return fixtures, baseline, archived


def inputs(repo, fixtures):
    frames, refs = {}, {}
    for name, pages in fixtures.items():
        if name == "replay150":
            selected = ((k, item, raw) for k, _, item, raw in score.inputs(repo))
        else:
            selected = first.selected(repo, pages)
        for key, item, raw in selected:
            require(key in pages and key not in frames, "unexpected article")
            frame = json.dumps(raw.decode(), ensure_ascii=False).encode() + b"\n"
            require(len(frame) <= eff.FRAME + 1, "oversize frame")
            frames[key], refs[key] = frame, item
    require(list(frames) == [k for group in fixtures.values() for k in group], "article order changed")
    return frames, refs


def identity(binary):
    require(set(binary) == {"version", "sha256"} and binary["version"] == "spider 0.68.0"
            and eff.ex.SHA.fullmatch(binary["sha256"]), "expected a 0.68 research build")
    return dict(spider=binary, modes=MODES, wcxb=score.REV, archives=ARCHIVES, columns=score.COLUMNS,
                rounds=eff.ROUNDS, script_sha256=digest(Path(__file__).read_bytes()))


def schedule(keys):
    # Reuse the full warmup, shuffled page orders and alternating starts.
    labels = dict(zip(eff.READERS, MODES, strict=True))
    for order, pair in eff.schedule(sorted(keys)):
        yield order, [labels[k] for k in pair]


def observe(workers, frames, refs, baseline):
    changes, passes = {}, []
    for i, (order, pair) in enumerate(schedule(baseline)):
        observations = []
        for name in pair:
            proc = workers[name]
            ns, kib, out = batch.run_pass(proc, "article", order, frames)
            stamps = {}
            for key, (text, status) in out.items():
                text, status = cohorts.peer.normalized("spider", text, status)
                if not i:
                    row = score.count(refs[key], text, status)
                    if row != baseline[key]:
                        require(name == "resolve_streams" and baseline[key][-2] == "abstain",
                                "changed default or nonempty article")
                        changes[key] = row
                stamps[key] = [status, digest(text.encode())]
            expected = baseline if name == "default" else baseline | changes
            require(stamps == {k: r[-2:] for k, r in expected.items()}, "article output drift")
            proc.expected_exit = int(any(s != "ok" for s, _ in stamps.values()))
            observations.append([name, ns if i else None, kib, eff.commitment(order, stamps)])
            del out
        passes.append(observations)
        print("Completed pair", i, file=sys.stderr, flush=True)
    return changes, passes


def measure(binary, repo, fixtures, baseline):
    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    cpu = next(iter(os.sched_getaffinity(0)))
    info = identity(score.articles.binary_info(binary))
    frames, refs = inputs(repo, fixtures)
    with ExitStack() as stack:
        old = signal.signal(signal.SIGALRM, eff.expired)
        stack.callback(signal.signal, signal.SIGALRM, old)
        workers = {k: stack.enter_context(eff.worker([binary, *args])) for k, args in MODES.items()}
        changes, passes = observe(workers, frames, refs, baseline)
    require(identity(score.articles.binary_info(binary)) == info and os.sched_getaffinity(0) == {cpu},
            "build, script or CPU changed")
    return dict(identity=info, system=platform.platform(), cpu=cpu, python=platform.python_version(),
                changes=changes, passes=passes)


def timing(passes, readers):
    times, memory = ({k: [] for k in MODES}, {k: [] for k in MODES})
    stamps = {k: {p: row[-2:] for p, row in readers[k].items()} for k in MODES}
    keys = readers["default"]
    for i, ((order, pair), observations) in enumerate(zip(schedule(keys), passes, strict=True)):
        for name, (reader, ns, kib, sha) in zip(pair, observations, strict=True):
            require(name == reader and sha == eff.commitment(order, stamps[name]), "reader or output drift")
            require(type(kib) is int and kib > 0, "invalid retained PSS")
            if not i:
                require(ns is None, "timed warmup")
                continue
            require(type(ns) is int and ns > 0, "invalid time")
            times[name].append(ns)
            memory[name].append(kib)
    workers = {k: dict(median_wall_ns=median(times[k]), pages_s=len(keys)*1e9/median(times[k]),
                       retained_pss_kib=median(memory[k])) for k in MODES}
    ratios = [b/a for a, b in zip(times["default"], times["resolve_streams"], strict=True)]
    return dict(workers=workers, median_paired_resolve_over_default_ns=median(ratios),
                resolve_faster_rounds=sum(r < 1 for r in ratios))


def scores(keys, readers):
    result = {}
    for name, rows in readers.items():
        values = [rows[k] for k in keys]
        counts = Counter(v[-2] for v in values)
        result[name] = dict(statuses=dict(counts), empty=sum(v[0]+v[1] == 0 for v in values),
                            errors=counts["error"], word_f1=float(sum(map(cohorts.outcome, values))/len(keys)),
                            four_f1=cohorts.four_per_page(values))
    paired = {}
    for metric, start in (("word", 0), ("four", 3)):
        deltas = [cohorts.outcome(readers["resolve_streams"][k][start:]) -
                  cohorts.outcome(readers["default"][k][start:]) for k in keys]
        paired[metric] = dict(wins=sum(x > 0 for x in deltas), ties=deltas.count(0),
                              losses=sum(x < 0 for x in deltas), difference=float(sum(deltas)/len(keys)))
    return dict(pages=len(keys), readers=result, resolve_minus_default=paired)


def summarize(report, fixtures, baseline, archived):
    require(set(report) == {"identity", "cpu", "system", "python", "passes", "changes"}
            and report["identity"] == identity(report["identity"]["spider"])
            and report["system"].startswith("Linux-") and type(report["cpu"]) is int and report["cpu"] >= 0,
            "unexpected protocol or environment")
    pages = {k: v for group in fixtures.values() for k, v in group.items()}
    for k, row in report["changes"].items():
        require(k in baseline and baseline[k][-2] == "abstain" and row[-2] in ("ok", "error"),
                "invalid change to default article")
        # Replay uses CLI status names for errors. Keep the batch status in the report.
        check = [*row[:-2], "exit 2", row[-1]] if row[-2] == "error" else row
        cohorts.replay.validate_row(check, pages[k], archived[k])
    readers = dict(default=baseline, resolve_streams=baseline | report["changes"], archived_trafilatura=archived)
    return dict(groups={name: scores(group, readers) for name, group in fixtures.items()},
                pooled=scores(pages, readers), timing=timing(report["passes"], readers),
                observations_sha256=eff.ex.commitment(report))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--measure", type=Path)
    mode.add_argument("--verify", type=Path)
    cli.add_argument("--spider", type=Path)
    cli.add_argument("--wcxb", type=Path)
    args = cli.parse_args()
    if any(bool(arg) != bool(args.measure) for arg in (args.spider, args.wcxb)):
        cli.error("provide --spider and --wcxb only for --measure")
    if args.measure and args.measure.exists():
        cli.error("use a new report path")
    sources = archive()
    if args.measure:
        report = measure(args.spider.resolve(strict=True), args.wcxb, *sources[:2])
        summary = summarize(report, *sources)
        with args.measure.open("x") as out:
            print(json.dumps(dict(report, summary=summary), indent=2), file=out)
    else:
        report = cohorts.read(args.verify)
        saved = report.pop("summary")
        summary = summarize(report, *sources)
        require(eff.ex.commitment(summary) == eff.ex.commitment(saved), "summary drift")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
