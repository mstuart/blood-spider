"""Score all preselected WCXB articles once, verify a report, or replay one binary."""

import argparse
import json
import platform
import re
import sys
from collections import Counter, defaultdict
from math import fsum
from pathlib import Path
from random import Random
from statistics import quantiles
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from articles import run as articles

from membership import PIN, REV, digest, manifest, records, require

ARCHIVE = HERE / "results.json"
ARCHIVE_PIN = "5fba6cbe9376bfa3559d0228dfbaa5002ec49029b0d5d00b94cf7d0d674138dc"
FROZEN = {
    "candidate": "7600bedaf1629e91d511e9fc7ebb6f47a5d955eebdffa93b2dbd7bc736bd3af5",
    "previous": "65fa6d0f5dabc8c6d89e0e34d86947847a18f31305e52743de801a2f186cae52",
}
SEED, DRAWS = 1400, 10000
COLUMNS = [
    "matched_words",
    "extra_words",
    "missing_words",
    "matched_four",
    "extra_four",
    "missing_four",
    "exact_tokens",
    "with_found",
    "without_found",
    "status",
    "output_sha256",
]


def count(item, prediction, status):
    # WCXB uses lowercase Unicode words, retaining repeated occurrences.
    ref = item["main_content"]
    truth = Counter(re.findall(r"\w+", ref.lower()))
    text = prediction.lower()
    words = Counter(re.findall(r"\w+", text))
    overlap = (truth & words).total()
    four = articles.compare(articles.TOKEN.findall(ref), articles.TOKEN.findall(prediction))
    snippets = [sum(s.lower() in text for s in item[side]) for side in ("with", "without")]
    if status == "ok" and not prediction.strip():
        status = "empty"
    return [
        overlap,
        words.total() - overlap,
        truth.total() - overlap,
        *four,
        *snippets,
        status,
        digest(prediction.encode()),
    ]


def word_scores(row):
    hit, extra, missed = row[:3]
    if not hit:
        return 0.0, 0.0, 0.0
    p, r = hit / (hit + extra), hit / (hit + missed)
    return p, r, 2 * p * r / (p + r)


def summary(rows, labels):
    p, r, f1 = (fsum(values) / len(rows) for values in zip(*(word_scores(row) for row in rows)))
    with_rate, without_rate = (
        fsum(row[7 + i] / label[i] for row, label in zip(rows, labels, strict=True)) / len(rows)
        for i in (0, 1)
    )
    statuses = [row[-2] for row in rows]
    return {
        "word": {"precision": p, "recall": r, "f1": f1},
        "four": articles.summarize([row[3:7] for row in rows]),
        "with_rate": with_rate,
        "without_rate": without_rate,
        "exact": sum(row[6] for row in rows),
        "empty": sum(row[0] + row[1] == 0 for row in rows),
        "abstentions": statuses.count("abstain"),
        "errors": sum(s not in ("ok", "empty", "abstain") for s in statuses),
    }


def check_scoring():
    # Low word recall and empty output both enter WCXB's page average.
    ref = {"main_content": "One one two three", "with": ["One", "two three"], "without": ["spam"]}
    partial = count(ref, "ONE ONE ONE spam", "ok")
    empty = count(ref, "", "abstain")
    require(partial[:9] == [2, 2, 2, 0, 1, 1, 0, 1, 1], "word or snippet counting")
    metrics = summary([partial, empty], [[2, 1], [2, 1]])
    require(metrics["word"] == {"precision": 0.25, "recall": 0.25, "f1": 0.25}, "page denominator")
    require(metrics["without_rate"] == 0.5 and metrics["with_rate"] == 0.25, "snippet rates")
    ordered = count(ref, "One one two three", "ok")
    scrambled = count(ref, "three two one One", "ok")
    require(
        ordered[:3] == scrambled[:3] and ordered[3:7] == [1, 0, 0, 1] and scrambled[3:7] == [0, 1, 1, 0],
        "order and case",
    )


def bootstrap(readers):
    sites = defaultdict(list)
    for index, (site, *_) in enumerate(manifest().values()):
        sites[site].append(index)
    peers = ("previous", "trafilatura")
    scores = {k: [word_scores(row)[2] for row in run["rows"]] for k, run in readers.items()}
    # Sum paired page differences within each site. Each draw weights a
    # sampled domain by its number of retained pages, including repetitions.
    clusters = [
        (len(ids), *(fsum(scores["candidate"][i] - scores[p][i] for i in ids) for p in peers))
        for ids in sites.values()
    ]
    rng = Random(SEED)
    changes = {p: [] for p in peers}
    for _ in range(DRAWS):
        n, *totals = map(fsum, zip(*rng.choices(clusters, k=len(clusters))))
        for p, total in zip(peers, totals, strict=True):
            changes[p].append(total / n)
    result = {}
    for p, values in changes.items():
        bounds = quantiles(values, n=40, method="inclusive")
        delta = readers["candidate"]["scores"]["word"]["f1"] - readers[p]["scores"]["word"]["f1"]
        result[p] = {"delta": round(delta, 8), "low": round(bounds[0], 8), "high": round(bounds[-1], 8)}
    return {"domains": len(sites), "draws": DRAWS, "seed": SEED, "word_f1_differences": result}


def verify(report, frozen=False):
    pages = manifest()
    require(
        report["wcxb"] == REV and report["manifest"] == PIN and report["ids"] == list(pages), "wrong inputs"
    )
    require(report["columns"] == COLUMNS, "wrong columns")
    labels = report["snippet_totals"]
    require(
        len(labels) == len(pages)
        and all(len(r) == 2 and all(type(n) is int and n > 0 for n in r) for r in labels),
        "invalid snippet counts",
    )
    require(list(map(sum, zip(*labels))) == [596, 479], "wrong snippet totals")
    readers = report["readers"]
    require(set(readers) == {"candidate", "previous", "trafilatura"}, "wrong reader set")
    require(readers["trafilatura"]["version"] == "2.4.0", "wrong Trafilatura version")
    for name, run in readers.items():
        if name in FROZEN:
            require(
                re.fullmatch("[0-9a-f]{64}", run["sha256"]) and run["version"].startswith("spider "),
                "reader identity",
            )
            if frozen:
                require(
                    run["sha256"] == FROZEN[name] and run["version"] == "spider 0.13.0", "unexpected build"
                )
        for page, row, label in zip(pages.values(), run["rows"], labels, strict=True):
            require(
                len(row) == len(COLUMNS) and all(type(n) is int and n >= 0 for n in row[:-2]),
                "invalid counts",
            )
            hit, extra, missed, m4, e4, n4, exact, positive, negative, status, sha = row
            require(hit + missed == page[-1] and m4 + n4 == max(1, page[-1] - 3), "reference mismatch")
            require(exact in (0, 1) and (not exact or e4 + n4 == 0), "invalid token match")
            require(positive <= label[0] and negative <= label[1], "invalid snippet match")
            require(
                re.fullmatch("[0-9a-f]{64}", sha) and isinstance(status, str) and status,
                "status or output digest",
            )
            if status != "ok":
                require(
                    hit + extra + m4 + e4 + positive + negative == 0, "tokens after abstention or error"
                )
                require(status == "empty" or sha == digest(b""), "nonempty failure")
            else:
                require(sha != digest(b""), "empty successful output")
        require(run["scores"] == summary(run["rows"], labels), "score mismatch")
    require(report["bootstrap"] == bootstrap(readers), "interval mismatch")


def archived():
    data = ARCHIVE.read_bytes()
    require(digest(data) == ARCHIVE_PIN, "archived evidence changed")
    report = json.loads(data)
    verify(report, frozen=True)
    return report


def inputs(repo):
    pages = list(records(repo))
    require([row[0] for row in pages] == list(manifest()), "page order")
    return pages


def measure(args):
    import trafilatura
    from quality.run import checked_versions

    checked_versions()
    binaries = {"candidate": args.candidate.resolve(), "previous": args.previous.resolve()}
    readers = {k: articles.binary_info(binary) for k, binary in binaries.items()}
    if args.frozen:
        require(all(readers[k]["sha256"] == pin for k, pin in FROZEN.items()), "binary not frozen")
    readers["trafilatura"] = {"version": trafilatura.__version__}
    for run in readers.values():
        run["rows"] = []
    pages = inputs(args.wcxb)
    labels = []
    with TemporaryDirectory() as temp:
        path = Path(temp) / "page.html"
        for _, _, item, raw in pages:
            labels.append([len(item[k]) for k in ("with", "without")])
            path.write_bytes(raw)
            predictions = {k: articles.extract(binary, path) for k, binary in binaries.items()}
            html = raw.decode("utf-8")
            try:
                text = trafilatura.extract(html, include_comments=False)
            except Exception as exc:  # noqa: BLE001 - count reader failures on their original pages
                predictions["trafilatura"] = ("", type(exc).__name__)
            else:
                predictions["trafilatura"] = (text or "", "abstain" if text is None else "ok")
            for name, (text, status) in predictions.items():
                readers[name]["rows"].append(count(item, text, status))
    for name, run in readers.items():
        if name in binaries:
            require(articles.binary_info(binaries[name])["sha256"] == run["sha256"], "executable changed")
        run["scores"] = summary(run["rows"], labels)
    return {
        "wcxb": REV,
        "manifest": PIN,
        "ids": list(manifest()),
        "columns": COLUMNS,
        "python": platform.python_version(),
        "snippet_totals": labels,
        "readers": readers,
        "bootstrap": bootstrap(readers),
    }


def replay(repo, binary):
    rows = archived()["readers"]["candidate"]["rows"]
    info = articles.binary_info(binary)
    mismatches = []
    with TemporaryDirectory() as temp:
        path = Path(temp) / "page.html"
        for (key, _, _, raw), row in zip(inputs(repo), rows, strict=True):
            path.write_bytes(raw)
            text, status = articles.extract(binary, path)
            if status == "ok" and not text.strip():
                status = "empty"
            if [status, digest(text.encode())] != row[-2:]:
                mismatches.append(key)
    require(articles.binary_info(binary) == info, "executable changed")
    require(not mismatches, f"candidate outputs or statuses differ: {mismatches}")
    print(info, len(rows), "candidate output hashes and statuses match")


def main():
    check_scoring()
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--verify", action="store_true")
    group.add_argument("--replay", type=Path)
    group.add_argument("--measure", action="store_true")
    for name in ("candidate", "previous", "wcxb", "output"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--frozen", action="store_true")
    args = parser.parse_args()
    if args.verify:
        if args.output:
            report = json.loads(args.output.read_bytes())
            verify(report, args.frozen)
        else:
            report = archived()
    elif args.replay:
        if not args.wcxb:
            parser.error("--replay requires --wcxb")
        replay(args.wcxb, args.replay.resolve())
        return
    else:
        if not all((args.wcxb, args.candidate, args.previous, args.output)) or args.output.exists():
            parser.error("--measure requires --wcxb, --candidate, --previous and a new --output path")
        report = measure(args)
        with args.output.open("x") as f:
            json.dump(report, f, indent=2)
            f.write("\n")
        verify(report, args.frozen)
    print(report["bootstrap"])
    for name, run in report["readers"].items():
        print(name, run["scores"])


if __name__ == "__main__":
    main()
