"""Measure two warm native text workers on WCXB's original 150 labeled articles."""

import argparse
import json
import os
import platform
import signal
import sys
from collections import Counter
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from wcxb.readers64 import compare as batch
from wcxb.run import digest, require
from reader_throughput.peer_go import compare as peer

score = batch.score
NAMES = ("article", "go")
REFERENCE = HERE.parent / "readers64/results65.json"
REFERENCE_SHA = "d8842f4329986bf08129ab92992fae7b012b8632c9024891d3969b78fe333c20"


def reference(path):
    raw = path.read_bytes()
    if path.resolve() == REFERENCE.resolve():
        require(digest(raw) == REFERENCE_SHA, "archived reference changed")
    data = json.loads(raw, object_pairs_hook=batch.eff.ex.unique)
    require(data["spider"]["version"] in ("spider 0.65.0", "spider 0.66.0", "spider 0.67.0", "spider 0.68.0", "spider 0.69.0", "spider 0.70.0"),
            "expected Spider 0.65 through 0.70")
    require(data["summary"] == batch.summarize(data), "invalid article reference")
    return data


def schedule(ids):
    for i, (order, _) in enumerate(batch.schedule(ids)):
        if i:
            yield order, NAMES if i % 2 else NAMES[::-1]


def normalized(name, reply):
    text, status = reply
    if status == "ok" and not text.strip():
        return text, "empty"
    # The reference uses the final newline printed by article FILE --text.
    return (text + "\n" if name == "article" and status == "ok" else text), status


def isolated(command, name, order, frames):
    with batch.eff.worker(command) as proc:
        _, _, warm = batch.run_pass(proc, name, order, frames)
        ns, kib, outputs = batch.run_pass(proc, name, order, frames)
        require(outputs == warm, "warm-up drift")
        proc.expected_exit = int(name == "article" and any(s != "ok" for _, s in outputs.values()))
    return ns, kib, outputs


def stamp(order, outputs):
    return batch.eff.ex.commitment([[key, *outputs[key]] for key in order])


def measure(repo, binary, worker, spider):
    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    require(platform.python_version() == "3.12.14", "use Python 3.12.14")
    os.environ["GOMAXPROCS"] = "1"

    def check():
        require(score.articles.binary_info(binary) == spider, "Spider does not match --reference")
        require(digest(worker.read_bytes()) == peer.WORKER, "wrong Go worker")

    check()
    pages = score.inputs(repo)
    frames = {k: json.dumps(raw.decode(), ensure_ascii=False).encode() + b"\n" for k, _, _, raw in pages}
    require(all(len(v) <= batch.eff.FRAME + 1 for v in frames.values()), "oversized frame")
    commands = {"article": [binary, "batch", "article"], "go": [worker]}
    outputs, passes = {}, []
    old = signal.signal(signal.SIGALRM, batch.eff.expired)
    try:
        for order, pair in schedule(frames):
            observations = []
            for name in pair:
                ns, kib, result = isolated(commands[name], name, order, frames)
                require(outputs.setdefault(name, result) == result, "cross-pass drift")
                stamps = {}
                for k, value in result.items():
                    text, status = normalized(name, value)
                    stamps[k] = [status, digest(text.encode())]
                observations.append([name, ns, kib, stamp(order, stamps)])
            passes.append(observations)
            print("Completed pair", len(passes), file=sys.stderr, flush=True)
    finally:
        signal.signal(signal.SIGALRM, old)
    check()
    rows = {name: [score.count(item, *normalized(name, outputs[name][k])) for k, _, item, _ in pages]
            for name in NAMES}
    return dict(spider=spider, go_sha256=peer.WORKER, wcxb=score.REV, manifest=score.PIN,
                cpu=next(iter(os.sched_getaffinity(0))), python=platform.python_version(),
                platform=platform.platform(), ids=list(frames), rows=rows, columns=score.COLUMNS, passes=passes)


def metrics(ids, rows, passes):
    stamps = {name: dict(zip(ids, (r[-2:] for r in rows[name]), strict=True)) for name in NAMES}
    times = {n: [] for n in NAMES}
    memory = {n: [] for n in NAMES}
    for (order, pair), observations in zip(schedule(ids), passes, strict=True):
        for expected, (name, ns, kib, sha) in zip(pair, observations, strict=True):
            require(name == expected and all(type(v) is int and v > 0 for v in (ns, kib)), "wrong observation")
            require(sha == stamp(order, stamps[name]), "output or order drift")
            times[name].append(ns)
            memory[name].append(kib)
    ratios = [g / s for s, g in zip(times["article"], times["go"], strict=True)]
    return dict(median_paired_go_over_spider_ns=median(ratios), spider_faster_pairs=sum(r > 1 for r in ratios),
                workers={n: dict(pages_s=len(ids)*1e9/median(times[n]), retained_pss_kib=median(memory[n]))
                         for n in NAMES})


def summarize(data, reference):
    require(set(data) - {"summary"} == {"wcxb", "manifest", "ids", "rows", "passes", "cpu",
            "go_sha256", "spider", "python", "platform", "columns"}, "wrong report fields")
    require(data["wcxb"] == score.REV and data["manifest"] == score.PIN and data["columns"] == score.COLUMNS
            and data["ids"] == list(score.manifest()) and set(data["rows"]) == set(NAMES), "wrong dataset")
    require(data["spider"] == reference["spider"] and data["go_sha256"] == peer.WORKER
            and type(data["cpu"]) is int and data["cpu"] >= 0 and data["platform"].startswith("Linux-")
            and data["python"] == "3.12.14", "wrong environment")
    rows = data["rows"]
    require(rows["article"] == reference["rows"]["article"], "article reference drift")
    labels = score.archived()["snippet_totals"]
    readers = {}
    for name, values in rows.items():
        for row, fixture, label in zip(values, score.manifest().values(), labels, strict=True):
            require(len(row) == len(score.COLUMNS) and all(type(x) is int and x >= 0 for x in row[:-2]),
                    "invalid counts")
            hit, extra, missed, four, more, lost, exact, pos, neg, status, sha = row
            require(hit + missed == fixture[-1] and four + lost == max(1, fixture[-1] - 3), "wrong reference")
            require(exact in (0, 1) and (not exact or extra + missed + more + lost == 0)
                    and pos <= label[0] and neg <= label[1] and batch.eff.ex.SHA.fullmatch(sha), "bad row")
            if status == "ok":
                require(sha != digest(b""), "empty success")
            else:
                require(status in ("empty", "abstain", "error") and hit + extra + four + more + pos + neg == 0
                        and (status == "empty" or sha == digest(b"")), "nonempty failure")
        readers[name] = dict(rows=values, scores=score.summary(values, labels))
    group = dict(candidate=readers["article"], previous=readers["article"], trafilatura=readers["go"])
    interval = score.bootstrap(group)["word_f1_differences"]["trafilatura"]
    return dict(pages=len(data["ids"]), domains=len({v[0] for v in score.manifest().values()}),
                go_module="codeberg.org/readeck/go-readability/v2@v2.1.3", go_version="1.27.5",
                worker_source_sha256=digest((peer.HERE / "worker.go").read_bytes()),
                article_reference_sha256=batch.eff.ex.commitment(reference),
                statuses={name: dict(Counter(row[-2] for row in rows[name])) for name in NAMES},
                scores={name: readers[name]["scores"] for name in NAMES}, word_f1_minus_go=interval,
                observations_sha256=batch.eff.ex.commitment({k: v for k, v in data.items() if k != "summary"}),
                **metrics(data["ids"], rows, data["passes"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--measure", type=Path)
    modes.add_argument("--verify", type=Path)
    parser.add_argument("--reference", type=Path, default=REFERENCE,
                        help="readers64/compare.py report for the matching Spider 0.65 or 0.66 executable")
    for name in ("wcxb", "spider", "go"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    if any(bool(x) != bool(args.measure) for x in (args.wcxb, args.spider, args.go)):
        parser.error("provide --wcxb, --spider and --go only with --measure")
    ref = reference(args.reference)
    if args.measure:
        require(not args.measure.exists(), "use a new output path")
        data = measure(args.wcxb, args.spider.resolve(), args.go.resolve(), ref["spider"])
        data["summary"] = summarize(data, ref)
        with args.measure.open("x") as out:
            json.dump(data, out, separators=(",", ":"))
            out.write("\n")
    else:
        data = json.loads(args.verify.read_bytes(), object_pairs_hook=batch.eff.ex.unique)
        require(data["summary"] == summarize(data, ref), "summary drift")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
