"""Measure or verify Spider's WCXB collection comparison, or replay a trusted binary."""

import argparse
import gzip
import json
import logging
import platform
import re
import subprocess
import sys
from collections import Counter, defaultdict
from math import fsum
from pathlib import Path
from random import Random
from statistics import quantiles
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from wcxb import run as wcxb
from wcxb.run import digest, require

PIN = "3aa1d755c36bbaf0b50dc6cf12bed131d1b04cea8892e5424798c1d8c808cc76"
FROZEN = HERE / "freeze.json"
ARCHIVE = HERE / "results.json"
VERSION, PEER = "spider 0.18.0", "2.4.0"
SEED, DRAWS = 1800, 10000
GROUPS = ("development", "evaluation")
MODES = ("collection", "article")
READERS = (*MODES, "trafilatura")
SOURCES = ("run.py", "prepare_sample.py", "PROTOCOL.md", "manifest.json",
           "../wcxb/run.py", "../articles/run.py", "../articles/requirements.txt")


def manifest():
    raw = (HERE / "manifest.json").read_bytes()
    require(digest(raw) == PIN, "manifest changed")
    data = json.loads(raw)
    require(data["wcxb"] == wcxb.REV and data["shared_ids"] == 139, "source mismatch")
    for name, split, listing, collection, domains in (
        ("development", "test", 39, 33, 70), ("evaluation", "dev", 59, 31, 88)
    ):
        group = data[name]
        rows = group["rows"]
        require(group["split"] == split and not rows.keys() & group["excluded"].keys(), "split drift")
        kinds = Counter(row[0] for row in rows.values())
        require(kinds == group["retained"] == dict(listing=listing, collection=collection), "page counts")
        require(len({row[1] for row in rows.values()}) == group["domains"] == domains, "domains")
        require(all(min(row[-4:]) > 0 for row in rows.values()), "empty labels")
    first, second = (data[name]["rows"] for name in GROUPS)
    for i in (1, 2):
        require(not {row[i] for row in first.values()} & {row[i] for row in second.values()}, "overlap")
    return data


def freeze(candidate):
    info = wcxb.articles.binary_info(candidate)
    require(info["version"] == VERSION, "wrong Spider version")
    return dict(spider=info, trafilatura=PEER, python="3.12",
                files={name: digest((HERE / name).read_bytes()) for name in SOURCES})


def frozen():
    record = json.loads(FROZEN.read_bytes())
    require(record["files"] == {name: digest((HERE / name).read_bytes()) for name in SOURCES},
            "protocol, inputs or scoring code changed")
    require(record["spider"]["version"] == VERSION and record["trafilatura"] == PEER, "version drift")
    return record["spider"]


def fixtures(repo, group):
    cmd = ["git", "--no-replace-objects", "-C", repo, "cat-file", "--batch"]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        def blob(path):
            proc.stdin.write(f"{wcxb.REV}:{group['split']}/{path}\n".encode())
            proc.stdin.flush()
            oid, kind, size = proc.stdout.readline().split()
            require(kind == b"blob", "missing fixture")
            data = proc.stdout.read(int(size))
            require(proc.stdout.read(1) == b"\n", "short read")
            return oid.decode(), data

        for key, row in group["rows"].items():
            oid, packed = blob(f"html/{key}.html.gz")
            _, raw = blob(f"ground-truth/{key}.json")
            require(oid == row[2] and digest(raw) == row[3], f"input changed {key}")
            item = json.loads(raw)["ground_truth"]
            require(digest(item["main_content"].encode()) == row[4], "reference changed")
            html = gzip.decompress(packed)
            html.decode("utf-8")
            yield key, item, html
        proc.stdin.close()
        require(proc.wait() == 0, "git failed")


def native(binary, mode, path):
    try:
        proc = subprocess.run([binary, mode, path, "--text"], capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        return "", "timeout"
    if proc.returncode == 1 and not proc.stdout.strip():
        return "", "abstain"
    if proc.returncode:
        return "", f"exit {proc.returncode}"
    try:
        return proc.stdout.decode(), "ok"
    except UnicodeDecodeError:
        return "", "invalid UTF-8"


def intervals(pages, readers):
    sites = defaultdict(list)
    for i, row in enumerate(pages.values()):
        sites[row[1]].append(i)
    scores = {k: [wcxb.word_scores(r)[2] for r in v] for k, v in readers.items()}
    peers = READERS[1:]
    clusters = [
        (len(ids), *(fsum(scores["collection"][i] - scores[p][i] for i in ids) for p in peers))
        for ids in sites.values()
    ]
    rng = Random(SEED)
    samples = {peer: [] for peer in peers}
    for _ in range(DRAWS):
        n, *totals = map(fsum, zip(*rng.choices(clusters, k=len(clusters))))
        for peer, total in zip(peers, totals, strict=True):
            samples[peer].append(total / n)
    changes = {}
    for peer, values in samples.items():
        bounds = quantiles(values, n=40, method="inclusive")
        delta = (fsum(scores["collection"]) - fsum(scores[peer])) / len(pages)
        changes[peer] = dict(delta=round(delta, 8), low=round(bounds[0], 8), high=round(bounds[-1], 8))
    return dict(seed=SEED, draws=DRAWS, domains=len(sites), collection_minus=changes)


def check_row(reader, page, row):
    require(len(row) == len(wcxb.COLUMNS) and all(type(n) is int and n >= 0 for n in row[:-2]),
            "invalid counts")
    hits, extra, missing, four, plus, minus, exact, yes, no, status, sha = row
    words, tokens, required, unwanted = page[-4:]
    require(hits + missing == words and four + minus == max(1, tokens - 3), "reference size")
    require(exact in (0, 1) and (not exact or extra + missing + plus + minus == 0), "exact match")
    require(yes <= required and no <= unwanted, "snippet counts")
    require(re.fullmatch("[0-9a-f]{64}", sha), "invalid digest")
    if status == "ok":
        require(sha != digest(b""), "empty success")
    else:
        errors = r"exit -?[1-9]\d*|timeout|invalid UTF-8" if reader in MODES else r"[A-Z]\w*"
        require(status in ("empty", "abstain") or re.fullmatch(errors, status), "invalid status")
        require(hits + extra + four + plus + yes + no == 0, "nonempty failure")
        require(status == "empty" or sha == digest(b""), "failure with output")


def summarize(pages, readers):
    require(set(readers) == set(READERS), "reader set")
    for name, rows in readers.items():
        for page, row in zip(pages.values(), rows, strict=True):
            check_row(name, page, row)
    scores = {}
    for kind in ("all", "listing", "collection"):
        ids = [i for i, row in enumerate(pages.values()) if kind == "all" or row[0] == kind]
        labels = [row[-2:] for row in pages.values() if kind == "all" or row[0] == kind]
        scores[kind] = {k: wcxb.summary([rows[i] for i in ids], labels) for k, rows in readers.items()}
    return dict(scores=scores, bootstrap=intervals(pages, readers))


def measure(repo, binary, group):
    import trafilatura

    inputs = []
    readers = {name: [] for name in READERS}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for _, item, html in fixtures(repo, group):
            inputs.append(digest(html))
            path.write_bytes(html)
            for mode in MODES:
                readers[mode].append(wcxb.count(item, *native(binary, mode, path)))
            try:
                result = trafilatura.extract(html.decode(), include_comments=False)
            except Exception as exc:  # Keep reader exceptions in the denominator.
                text, status = "", type(exc).__name__
            else:
                text, status = result or "", "abstain" if result is None else "ok"
            readers["trafilatura"].append(wcxb.count(item, text, status))
    return dict(ids=list(group["rows"]), input_sha256=inputs, readers=readers,
                **summarize(group["rows"], readers))


def verify(data, report, strict):
    require(report["wcxb"] == wcxb.REV and report["manifest"] == PIN, "unexpected inputs")
    require(report["columns"] == wcxb.COLUMNS and report["trafilatura"] == PEER, "settings changed")
    require(re.fullmatch(r"3\.12\.\d+", report["python"]), "Python version")
    info = report["spider"]
    require(info["version"] == VERSION and re.fullmatch("[0-9a-f]{64}", info["sha256"]), "binary identity")
    if strict:
        require(info == frozen(), "wrong binary")
    for name in GROUPS:
        pages, group = data[name]["rows"], report[name]
        require(group["ids"] == list(pages), "page order")
        hashes = group["input_sha256"]
        require(len(hashes) == len(pages) and all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes),
                "invalid input hashes")
        stats = summarize(pages, group["readers"])
        require(all(group[k] == v for k, v in stats.items()), "score or interval changed")


def replay(repo, binary, data, report):
    info = wcxb.articles.binary_info(binary)
    differences = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for name in GROUPS:
            expected = report[name]["readers"]
            for i, (key, item, html) in enumerate(fixtures(repo, data[name])):
                require(digest(html) == report[name]["input_sha256"][i], "HTML digest changed")
                path.write_bytes(html)
                for mode in MODES:
                    if wcxb.count(item, *native(binary, mode, path)) != expected[mode][i]:
                        differences.append((name, key, mode))
    require(info == wcxb.articles.binary_info(binary), "binary changed during replay")
    require(not differences, f"output, status or counts changed for {differences}")
    print(info, "matched both modes on all 162 pages")


def save(path, report):
    with path.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    print(digest(path.read_bytes()), path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for name in ("development", "measure", "verify"):
        modes.add_argument("--" + name, action="store_true")
    for name in ("replay", "freeze"):
        modes.add_argument("--" + name, type=Path)
    for name in ("wcxb", "candidate", "output"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--frozen", action="store_true")
    args = parser.parse_args()
    wcxb.check_scoring()
    data = manifest()
    if args.freeze:
        save(FROZEN, freeze(args.freeze.resolve(strict=True)))
        return
    if not args.verify and not args.wcxb:
        parser.error("--wcxb is required to read the corpus")
    if args.measure or args.development:
        from quality.run import checked_versions
        import trafilatura

        checked_versions()
        # Keep third-party diagnostics from printing page text. Failures are recorded by type.
        logging.disable(logging.CRITICAL)
        require(sys.version_info[:2] == (3, 12) and trafilatura.__version__ == PEER, "reader environment")
        if not args.candidate or (args.measure and not args.output) or (args.output and args.output.exists()):
            parser.error("provide --candidate and a new --output path for --measure")
        binary = args.candidate.resolve(strict=True)
        info = wcxb.articles.binary_info(binary)
        if args.measure:
            require(info["version"] == VERSION, "unexpected Spider version")
            pin = frozen()
            if args.frozen:
                require(info == pin, "wrong candidate")
        report = dict(wcxb=wcxb.REV, manifest=PIN, columns=wcxb.COLUMNS, python=platform.python_version(),
                      spider=info, trafilatura=PEER)
        for name in GROUPS if args.measure else ("development",):
            report[name] = measure(args.wcxb, binary, data[name])
        require(info == wcxb.articles.binary_info(binary), "binary changed during measurement")
        if args.measure:
            verify(data, report, args.frozen)
        if args.output:
            save(args.output, report)
    else:
        raw = (args.output or ARCHIVE).read_bytes()
        if not args.output:
            checks = (HERE / "results.sha256").read_text().splitlines()
            require(checks == [f"{digest(path.read_bytes())}  {path.name}" for path in (FROZEN, ARCHIVE)],
                    "archive changed")
        report = json.loads(raw)
        verify(data, report, args.frozen or not args.output)
        if args.replay:
            replay(args.wcxb, args.replay.resolve(strict=True), data, report)
            return
    for name in GROUPS if not args.development else ("development",):
        group = report[name]
        print(name, group["bootstrap"])
        for kind, scores in group["scores"].items():
            print(kind, {reader: round(value["word"]["f1"], 5) for reader, value in scores.items()})


if __name__ == "__main__":
    main()
