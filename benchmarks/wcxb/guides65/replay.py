"""Paired offline Spider article regression check. Run from the repository root."""

import argparse
import json
import os
import platform
import signal
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from time import sleep

sys.path.insert(0, str(Path("benchmarks").resolve()))
from wcxb import run as score
from reserved import run as first
from prospective import run as second
from wcxb.readers64 import compare as batch
from wcxb.run import digest, require

first.wcxb = score
VERSIONS = {"previous": "spider 0.64.0", "candidate": "spider 0.65.0"}
PAIRS = {
    "64-65": VERSIONS,
    "65-66": {"previous": "spider 0.65.0", "candidate": "spider 0.66.0"},
    "66-67": {"previous": "spider 0.66.0", "candidate": "spider 0.67.0"},
    "67-68": {"previous": "spider 0.67.0", "candidate": "spider 0.68.0"},
}
SPLITS = ("development330", "comparison295")
SOURCES = {
    SPLITS[0]: first.ARCHIVE_PIN,
    SPLITS[1]: "b553b8f5e7df254c9abf98e9883157c65419d731725cf4e4301d8a952195b392",
}
ROUNDS = 4


def cohorts():
    score.check_scoring()
    results = {}
    for name, module in zip(SPLITS, (first, second), strict=True):
        raw = (module.HERE / "results.json").read_bytes()
        require(digest(raw) == SOURCES[name], "historical report changed")
        data = json.loads(raw)
        if module is first:
            fixtures = first.manifest()
            first.verify(data, fixtures, True)
        else:
            second.verify(data, second.select(), second.frozen())
            fixtures = data["fixtures"]
        results[name] = (fixtures, data["readers"]["trafilatura"], module)
    return results


def schedule(ids):
    for i in range(ROUNDS):
        order = sorted(ids, key=lambda k: digest(f"guides65/{i}/{k}".encode()))
        yield order, list(VERSIONS)[::1 if i % 2 == 0 else -1]


def isolated(binary, frames, order):
    # A new worker gets a complete untimed pass before each timed pass.
    with batch.eff.worker([binary, "batch", "article"]) as proc:
        _, _, warm = batch.run_pass(proc, "article", order, frames)
        ns, kib, outputs = batch.run_pass(proc, "article", order, frames)
        require(warm == outputs, "worker output drift")
        proc.expected_exit = int(any(status != "ok" for _, status in outputs.values()))
        return ns, kib, outputs


def direct(binary, html):
    # A private in-memory file keeps the saved input off disk.
    with os.fdopen(os.memfd_create("wcxb"), "wb") as stream:
        stream.write(html)
        stream.flush()
        path = f"/proc/{os.getpid()}/fd/{stream.fileno()}"
        for attempt in range(6):
            try:
                return score.articles.extract(binary, path)
            except BlockingIOError:
                if attempt == 5:
                    raise
                sleep(0.1 * 2**attempt)


def measure_group(binaries, pages):
    frames = {k: json.dumps(raw.decode(), ensure_ascii=False).encode() + b"\n" for k, _, raw in pages}
    require(all(len(v) <= batch.eff.FRAME + 1 for v in frames.values()), "oversized input")
    predictions, passes = {}, []
    old = signal.signal(signal.SIGALRM, batch.eff.expired)
    try:
        for order, pair in schedule(frames):
            observations = []
            for name in pair:
                ns, kib, outputs = isolated(binaries[name], frames, order)
                require(outputs == predictions.setdefault(name, outputs), "cross-pass drift")
                observations.append([name, ns, kib])
            passes.append(observations)
    finally:
        signal.signal(signal.SIGALRM, old)
    rows = {name: [] for name in VERSIONS}
    for key, item, raw in pages:
        for name, binary in binaries.items():
            text, status = direct(binary, raw)
            body, state = predictions[name][key]
            require(text.rstrip("\n") == body.rstrip("\n") and
                    (status if status in ("ok", "abstain") else "error") == state,
                    f"{key} batch and article results differ")
            rows[name].append(score.count(item, text, status))
    return dict(ids=list(frames), rows=rows, passes=passes)


def measure(repo, binaries, sources, versions=VERSIONS):
    require(platform.system() == "Linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    info = {k: score.articles.binary_info(b) for k, b in binaries.items()}
    require({k: v["version"] for k, v in info.items()} == versions, "wrong releases")
    groups = {}
    for name, (fixtures, _, _) in sources.items():
        # Both archives supply the same pinned seven-field fixture format.
        pages = list(first.selected(repo, fixtures))
        require([key for key, _, _ in pages] == list(fixtures), "page order mismatch")
        groups[name] = measure_group(binaries, pages)
        print(name, changes(groups[name]), flush=True)
    require(info == {k: score.articles.binary_info(b) for k, b in binaries.items()}, "binary changed")
    return dict(wcxb=score.REV, sources=SOURCES, columns=score.COLUMNS, binaries=info, groups=groups,
                python=platform.python_version(), system=platform.platform(), cpu=next(iter(os.sched_getaffinity(0))))


def changes(data):
    result = {}
    for key, before, after in zip(data["ids"], data["rows"]["previous"], data["rows"]["candidate"], strict=True):
        if before[-2:] == after[-2:]:
            require(before == after, "identical output with different counts")
            continue
        delta = score.word_scores(after)[2] - score.word_scores(before)[2]
        result[key] = dict(word_f1_delta=delta, matched_delta=after[0]-before[0], extra_delta=after[1]-before[1],
                           outcome="gain" if delta > 0 else "loss" if delta < 0 else "tie")
    return result


def validate_row(row, fixture, peer):
    require(len(row) == len(score.COLUMNS) and all(type(n) is int and n >= 0 for n in row[:-2]),
            "invalid counts")
    matched, extra, missed, four, plus, minus, exact, pos, neg, status, sha = row
    require(matched + missed == fixture[-3] and four + minus == peer[3] + peer[5], "reference drift")
    require(exact in (0, 1) and (not exact or extra + missed + plus + minus == 0), "wrong token match")
    require(pos <= fixture[-2] and neg <= fixture[-1] and batch.eff.ex.SHA.fullmatch(sha), "wrong snippets or digest")
    if status == "ok":
        require(sha != digest(b""), "empty success")
    else:
        require(status in ("abstain", "empty", "exit 2", "timeout", "invalid UTF-8")
                and matched + extra + four + plus + pos + neg == 0
                and (status == "empty" or sha == digest(b"")), "nonempty failure")


def efficiency(group):
    times = {name: [] for name in VERSIONS}
    memory = {name: [] for name in VERSIONS}
    for (_, pair), observations in zip(schedule(group["ids"]), group["passes"], strict=True):
        for name, (reader, ns, kib) in zip(pair, observations, strict=True):
            require(reader == name and all(type(n) is int and n > 0 for n in (ns, kib)), "invalid measurement")
            times[name].append(ns)
            memory[name].append(kib)
    return dict(workers={name: dict(pages_s=len(group["ids"]) * 1e9 / median(times[name]),
                                    retained_pss_kib=median(memory[name])) for name in VERSIONS},
                paired_candidate_over_previous_ns=median(
                    b / a for a, b in zip(times["previous"], times["candidate"], strict=True)))


def summarize(data, sources, versions=VERSIONS):
    require(data["wcxb"] == score.REV and data["sources"] == SOURCES and data["columns"] == score.COLUMNS,
            "unexpected sources")
    require(set(data["groups"]) == set(SPLITS) and set(data["binaries"]) == set(VERSIONS), "wrong inputs")
    for name, binary in data["binaries"].items():
        require(binary["version"] == versions[name] and batch.eff.ex.SHA.fullmatch(binary["sha256"]), "wrong build")
    result = {}
    for name, (fixtures, peer, module) in sources.items():
        group = data["groups"][name]
        require(group["ids"] == list(fixtures) and set(group["rows"]) == set(VERSIONS), "wrong cohort")
        readers = {"trafilatura": peer}
        for reader, rows in group["rows"].items():
            for row, fixture, prior in zip(rows, fixtures.values(), peer["rows"], strict=True):
                validate_row(row, fixture, prior)
            readers[reader] = dict(rows=rows, scores=second.summary(rows, fixtures))
        delta = changes(group)
        counts = Counter(change["outcome"] for change in delta.values())
        result[name] = dict(pages=len(fixtures), unchanged=len(fixtures)-len(delta), changes=delta,
                            gains=counts["gain"], losses=counts["loss"], ties=counts["tie"],
                            scores={key: value["scores"] for key, value in readers.items()},
                            bootstrap=module.intervals(fixtures, readers), efficiency=efficiency(group))
    return dict(groups=result, observations_sha256=second.commitment(
        {k: v for k, v in data.items() if k != "summary"}))


def add_pair_argument(parser):
    parser.add_argument("--pair", choices=tuple(PAIRS), default="64-65",
                        help="require the specified previous and candidate Spider releases (default: %(default)s)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--measure", type=Path)
    modes.add_argument("--verify", type=Path)
    for option in (*VERSIONS, "wcxb"):
        parser.add_argument("--" + option, type=Path)
    add_pair_argument(parser)
    args = parser.parse_args()
    versions = PAIRS[args.pair]
    sources = cohorts()
    if args.measure:
        if args.measure.exists() or not (args.wcxb and args.previous and args.candidate):
            parser.error("provide both readers, --wcxb, and a new report path")
        binaries = {name: getattr(args, name).resolve(strict=True) for name in VERSIONS}
        data = measure(args.wcxb, binaries, sources, versions)
        data["summary"] = summarize(data, sources, versions)
        with args.measure.open("x") as stream:
            json.dump(data, stream, separators=(",", ":"))
            stream.write("\n")
    else:
        data = json.loads(args.verify.read_bytes(), object_pairs_hook=batch.eff.ex.unique)
        require(data["summary"] == summarize(data, sources, versions), "summary drift")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
