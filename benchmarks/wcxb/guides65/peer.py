"""Time isolated Spider and Trafilatura workers on the same two article cohorts as replay.py."""

import argparse
import json
import os
import platform
import signal
import sys
from importlib.metadata import version
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay
from replay import batch, require, score, second

NAMES = {"previous": "trafilatura", "candidate": "spider"}
PACKAGES = dict(line.split("==") for line in (HERE / "../../articles/requirements.txt").read_text().splitlines())


def pair_order(ids):
    for keys, pair in replay.schedule(ids):
        yield keys, [NAMES[reader] for reader in pair]


def run_peer(frames, keys):
    # This process loads the extractor only, never the corpus or reference answers.
    command = [sys.executable, "-I", "-B", batch.__file__, "--peer"]
    with batch.eff.worker(command) as proc:
        proc.expected_exit = 0
        _, _, warm = batch.run_pass(proc, "trafilatura", keys, frames)
        ns, kib, outputs = batch.run_pass(proc, "trafilatura", keys, frames)
        require(warm == outputs, "Trafilatura changed between warm-up and measurement")
        return ns, kib, outputs


def normalized(name, text, status):
    # Match the CLI's final line feed for the article output digest.
    if name == "spider" and status == "ok":
        return text + "\n", status
    return text, status


def measure_group(binary, pages, group):
    frames = {k: json.dumps(raw.decode(), ensure_ascii=False).encode() + b"\n" for k, _, raw in pages}
    require(all(len(v) <= batch.eff.FRAME + 1 for v in frames.values()), "oversized frame")
    outputs, passes = {}, []
    for i, (keys, pair) in enumerate(pair_order(frames), 1):
        measurements = []
        for name in pair:
            if name == "spider":
                ns, kib, result = replay.isolated(binary, frames, keys)
            else:
                ns, kib, result = run_peer(frames, keys)
            require(result == outputs.setdefault(name, result), f"{name} changed between rounds")
            measurements.append([name, ns, kib])
        passes.append(measurements)
        print(group, "round", i, file=sys.stderr, flush=True)
    rows = {
        name: [score.count(item, *normalized(name, *results[k])) for k, item, _ in pages]
        for name, results in outputs.items()
    }
    return dict(ids=list(frames), passes=passes, rows=rows)


def measure(binary, repo, cohorts, versions=replay.VERSIONS):
    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    require(platform.python_version() == "3.12.14" and all(version(k) == v for k, v in PACKAGES.items()),
            "use CPython 3.12.14 and the pinned article dependencies")
    info = score.articles.binary_info(binary)
    require(info["version"] == versions["candidate"], "wrong reader version")
    groups = {}
    old = signal.signal(signal.SIGALRM, batch.eff.expired)
    try:
        for group, (fixtures, _, _) in cohorts.items():
            pages = list(replay.first.selected(repo, fixtures))
            require([k for k, _, _ in pages] == list(fixtures), "unexpected page order")
            groups[group] = measure_group(binary, pages, group)
    finally:
        signal.signal(signal.SIGALRM, old)
    require(score.articles.binary_info(binary) == info, "executable changed")
    return dict(spider=info, python=platform.python_version(), packages=PACKAGES,
                cpu=next(iter(os.sched_getaffinity(0))), system=platform.platform(), groups=groups)


def metrics(ids, passes):
    times = {k: [] for k in NAMES.values()}
    pss = {k: [] for k in NAMES.values()}
    for (_, pair), observations in zip(pair_order(ids), passes, strict=True):
        for reader, (name, ns, kib) in zip(pair, observations, strict=True):
            require(name == reader and all(type(n) is int and n > 0 for n in (ns, kib)), "invalid measurement")
            times[name].append(ns)
            pss[name].append(kib)
    ratios = [b / a for a, b in zip(times["spider"], times["trafilatura"], strict=True)]
    workers = {name: dict(pages_s=len(ids)*1e9/median(times[name]), retained_pss_kib=median(pss[name]))
               for name in times}
    return dict(workers=workers, median_paired_trafilatura_over_spider_ns=median(ratios),
                spider_faster_rounds=sum(r > 1 for r in ratios))


def reference(path, cohorts, versions=replay.VERSIONS):
    data = json.loads(path.read_bytes(), object_pairs_hook=batch.eff.ex.unique)
    require(data["summary"] == replay.summarize(data, cohorts, versions), "invalid article replay")
    return data


def summarize(data, cohorts, prior):
    require(data["spider"] == prior["binaries"]["candidate"] and data["python"] == "3.12.14"
            and data["packages"] == PACKAGES and data["system"].startswith("Linux-")
            and type(data["cpu"]) is int and data["cpu"] >= 0, "unexpected environment")
    require(data["sources"] == replay.SOURCES and data["wcxb"] == score.REV
            and data["columns"] == score.COLUMNS and set(data["groups"]) == set(cohorts), "source drift")
    groups = {}
    for name, (fixtures, archive, module) in cohorts.items():
        group = data["groups"][name]
        require(group["ids"] == list(fixtures) and set(group["rows"]) == set(NAMES.values()), "wrong cohort")
        expected = prior["groups"][name]["rows"]["candidate"]
        require(group["rows"]["spider"] == expected, "batch scores, statuses or hashes differ from CLI replay")
        readers = {}
        for reader, rows in group["rows"].items():
            for row, fixture, saved in zip(rows, fixtures.values(), archive["rows"], strict=True):
                # A peer exception contributes zero on that page, like a native rejection.
                check = [*row[:-2], "exit 2", row[-1]] if row[-2] == "error" else row
                replay.validate_row(check, fixture, saved)
            readers[reader] = dict(rows=rows, scores=second.summary(rows, fixtures))
        diffs = [k for k, row, saved in zip(fixtures, readers["trafilatura"]["rows"], archive["rows"], strict=True)
                 if row != saved]
        previous = dict(rows=prior["groups"][name]["rows"]["previous"],
                        scores=prior["summary"]["groups"][name]["scores"]["previous"])
        boot = module.intervals(fixtures, dict(candidate=readers["spider"], previous=previous,
                                               trafilatura=readers["trafilatura"]))
        groups[name] = dict(pages=len(fixtures), domains=boot["domains"], peer_changes=diffs,
                            scores={key: reader["scores"] for key, reader in readers.items()},
                            word_f1_minus_trafilatura=boot["word_f1_differences"]["trafilatura"],
                            **metrics(fixtures, group["passes"]))
    return dict(groups=groups, observations_sha256=second.commitment(
        {k: v for k, v in data.items() if k != "summary"}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--measure", type=Path)
    modes.add_argument("--verify", type=Path)
    parser.add_argument("--wcxb", type=Path)
    parser.add_argument("--spider", type=Path)
    replay.add_pair_argument(parser)
    parser.add_argument("--reference", type=Path,
                        help="article replay for this pair (defaults to the matching candidate)")
    args = parser.parse_args()
    versions = replay.PAIRS[args.pair]
    path = args.reference or HERE / ("results.json" if args.pair == "64-65" else f"results{args.pair.split('-')[1]}.json")
    cohorts = replay.cohorts()
    if args.measure:
        if args.measure.exists() or not args.spider or not args.wcxb:
            parser.error("provide --spider, --wcxb and a new --measure path")
        data = measure(args.spider.resolve(strict=True), args.wcxb, cohorts, versions)
        data.update(wcxb=score.REV, sources=replay.SOURCES, columns=score.COLUMNS)
        data["summary"] = summarize(data, cohorts, reference(path, cohorts, versions))
        with args.measure.open("x") as out:
            json.dump(data, out, separators=(",", ":"))
            out.write("\n")
    else:
        data = json.loads(args.verify.read_bytes(), object_pairs_hook=batch.eff.ex.unique)
        require(data["summary"] == summarize(data, cohorts, reference(path, cohorts, versions)), "summary drift")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
