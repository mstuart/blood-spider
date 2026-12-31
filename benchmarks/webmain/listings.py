"""Compare plain and filtered collection text on the two known WebMainBench groups."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import followup
from run import counts, digest, engine, f1, plain, require, tokens

FLAGS = {"plain": [], "filtered": ["--filter-controls"]}


def observe(exe, path, flags, gold):
    try:
        proc = subprocess.run(
            [exe, "collection", path, "--text", "--large-file", *flags],
            timeout=30, capture_output=True, check=False,
        )
        if proc.returncode:
            status = "empty" if proc.returncode == 1 and not proc.stdout.strip() else "error"
            return counts(gold, "", status)
        text = proc.stdout.decode("utf-8")
        return counts(gold, text, "ok") if text.strip() else counts(gold, "", "empty")
    except subprocess.TimeoutExpired:
        return counts(gold, "", "timeout")
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return counts(gold, "", "error")


def check(row, words):
    length, hits, four, status, sha = row
    require(all(type(x) is int and x >= 0 for x in (length, hits, four)), "invalid counts")
    shorter = min(length, words)
    require(hits <= shorter and four <= min(hits, max(0, shorter - 3)), "impossible overlap")
    require(not four or hits >= 4, "impossible four-gram")
    require(status in followup.first.STATUSES and re.fullmatch("[0-9a-f]{64}", sha), "bad status")
    if status == "ok":
        require(sha != digest(""), "empty output")
    else:
        require(sha == digest("") and length == 0, "nonempty failure")


def summary(rows, groups, prior):
    require(list(rows) == sorted(prior), "missing, extra or unordered page")
    for key, values in rows.items():
        require(values.keys() == FLAGS.keys(), "wrong modes")
        for row in values.values():
            check(row, prior[key]["words"])
    result = {}
    for name, group in groups.items():
        for mode in FLAGS:
            values = [(rows[key][mode], prior[key]["words"]) for key in sorted(group)]
            result[f"{name}_{mode}"] = {
                "pages": len(values),
                "word": mean(f1(r, n, 1) for r, n in values),
                "four": mean(f1(r, n, 4) for r, n in values),
                **{s: sum(r[3] == s for r, _ in values) for s in ("empty", "error", "timeout")},
            }
    return result


def measure(exe, corpus, groups, prior, ids, pin):
    md = engine()
    pages = followup.first.load_pages(corpus.read_bytes(), groups["initial"] | groups["later"], ids, pin)
    rows = {}
    binary = digest(exe.read_bytes())
    version = subprocess.check_output([exe, "--version"], timeout=10, text=True).strip()
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for key in sorted(prior):
            source, label = pages[key]
            gold = tokens(plain(label, md))
            require(len(gold) == prior[key]["words"], "reference drift")
            path.write_bytes(source.encode())
            rows[key] = {mode: observe(exe, path, flags, gold) for mode, flags in FLAGS.items()}
    require(digest(exe.read_bytes()) == binary, "reader changed during replay")
    return {"version": version, "binary": binary, "rows": rows, "scores": summary(rows, groups, prior)}


def verify(report, groups, prior):
    require(re.fullmatch(r"spider 0\.\d+\.\d+", report["version"]), "unexpected version")
    require(re.fullmatch("[0-9a-f]{64}", report["binary"]), "invalid binary digest")
    require(report["scores"] == summary(report["rows"], groups, prior), "wrong summary")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for option in ("verify", "measure", "replay"):
        mode.add_argument("--" + option, metavar="REPORT", type=Path)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--corpus", type=Path)
    parser.add_argument("--previous", type=Path, help="also list differences from another report")
    args = parser.parse_args()
    if bool(args.spider) != bool(args.corpus) or bool(args.verify) == bool(args.spider):
        parser.error("use --spider and --corpus only with --measure or --replay")
    groups, prior, ids, pin = followup.baseline()
    if args.measure:
        report = measure(args.spider.resolve(strict=True), args.corpus, groups, prior, ids, pin)
        verify(report, groups, prior)
        followup.first.save(args.measure, report)
    else:
        report = json.loads((args.replay or args.verify).read_bytes())
        verify(report, groups, prior)
        if args.replay:
            fresh = measure(args.spider.resolve(strict=True), args.corpus, groups, prior, ids, pin)
            require(report["rows"] == fresh["rows"], "output drift")
            print("Matched both collection modes on all 388 pages")
    print(json.dumps(report["scores"], indent=2))
    if args.previous:
        previous = json.loads(args.previous.read_bytes())
        verify(previous, groups, prior)
        for key, entry in report["rows"].items():
            for mode, row in entry.items():
                old = previous["rows"][key][mode]
                if old != row:
                    words = prior[key]["words"]
                    print(key, mode, words, old[:4], row[:4], f1(old, words, 1), f1(row, words, 1))


if __name__ == "__main__":
    main()
