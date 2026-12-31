#!/usr/bin/env python3
"""Run four readers on previously reviewed pages, retaining counts and hashes only."""

import argparse
import json
import platform
import sys
import tempfile
import time
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "benchmarks")]
from quality import run as quality
from snippets import run as snippets

READERS = ("baseline", "native", "python", "trafilatura")
SOURCES = ("web.py", "common.py", "worker.py", "requirements.txt")


def source_hashes():
    return {file: quality.digest((ROOT / "spider_extract" / file).read_bytes()) for file in SOURCES}


def python_article(path):
    from spider_extract.worker import run

    doc, status = run({"file": str(path), "command": "article"})
    if len(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()) > 8 * 1024**2:
        raise ValueError("oversized result")
    return doc["text"], "abstain" if status else "ok"


def trafilatura_article(html):
    import trafilatura

    text = trafilatura.extract(
        html, fast=False, include_comments=False, include_tables=True, include_formatting=False
    )
    return text or "", "ok" if text is not None else "abstain"


def score(run, languages, dev):
    return {**snippets.report(run, languages), **snippets.splits(run, dev)}


def measure(args):
    from trafilatura.utils import normalize_unicode, remove_control_characters

    quality.checked_versions()
    metadata, pages = quality.inputs("snippets", args.corpus)
    quality.check(quality.fingerprint(metadata) == quality.INPUT_PINS["snippets"], "input drift")
    dev = set(quality.baseline("snippets")["dev_indices"])
    binaries = {"baseline": args.baseline.resolve(), "native": args.spider.resolve()}
    runs = {key: quality.articles.binary_info(path) for key, path in binaries.items()}
    runs["python"] = {"sources": source_hashes(), "lxml": version("lxml")}
    runs["trafilatura"] = {"version": version("trafilatura")}
    outputs = {key: [] for key in READERS}
    for run in runs.values():
        run.update(rows=[], status=[], elapsed_ns=0)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.html"
        for i, (label, html, _) in enumerate(pages):
            path.write_bytes(html.encode())
            # Rotate first call to distribute incidental scheduling and filesystem effects.
            offset = i % len(READERS)
            for key in READERS[offset:] + READERS[:offset]:
                run = runs[key]
                start = time.perf_counter_ns()
                try:
                    if key in binaries:
                        text, status = quality.articles.extract(binaries[key], path)
                    elif key == "python":
                        text, status = python_article(path)
                    else:
                        text, status = trafilatura_article(html)
                except Exception as error:  # noqa: BLE001 - score reader failures as empty
                    text, status = "", type(error).__name__
                run["elapsed_ns"] += time.perf_counter_ns() - start
                outputs[key].append(text)
                canonical = normalize_unicode(remove_control_characters(text))
                run["rows"].append(snippets.count(label, canonical))
                run["status"].append("empty" if status == "ok" and not canonical.strip() else status)
            if (i + 1) % 200 == 0:
                print(f"Scored {i + 1} pages", file=sys.stderr, flush=True)
    quality.check(source_hashes() == runs["python"]["sources"], "reader source changed")
    for key, binary in binaries.items():
        quality.check(quality.articles.binary_info(binary)["sha256"] == runs[key]["sha256"], "binary changed")
    for key, run in runs.items():
        run.update(
            output_sha256=quality.articles.digest(outputs[key]), scores=score(run, metadata["languages"], dev)
        )
    return {
        "revision": snippets.REVISION,
        "corpus_sha256": snippets.CORPUS_SHA,
        "inputs_sha256": quality.fingerprint(metadata),
        "split_sha256": snippets.SPLIT_SHA,
        "python": platform.python_version(),
        "system": platform.platform(),
        "columns": snippets.COLUMNS,
        "runs": runs,
    }


def verify(data):
    check = quality.check
    check(data["revision"] == snippets.REVISION and data["corpus_sha256"] == snippets.CORPUS_SHA, "corpus")
    check(data["inputs_sha256"] == quality.INPUT_PINS["snippets"], "input manifest")
    check(data["columns"] == snippets.COLUMNS and set(data["runs"]) == set(READERS), "layout")
    archived = quality.baseline("snippets")
    dev = archived["dev_indices"]
    check(quality.digest(json.dumps(dev).encode()) == data["split_sha256"] == snippets.SPLIT_SHA, "split")
    check(data["runs"]["trafilatura"]["version"] == "2.4.0", "Trafilatura version")
    for key, run in data["runs"].items():
        check(type(run["elapsed_ns"]) is int and run["elapsed_ns"] > 0, "elapsed time")
        check(quality.valid_digest(run["output_sha256"]), "output hash")
        if key in ("baseline", "native"):
            check(quality.valid_digest(run["sha256"]), "binary hash")
        if key == "python":
            check(
                set(run["sources"]) == set(SOURCES)
                and all(map(quality.valid_digest, run["sources"].values())),
                "sources",
            )
        for row, status, reference in zip(
            run["rows"], run["status"], archived["live"][snippets.ARTICLE]["rows"], strict=True
        ):
            check(all(type(n) is int and n >= 0 for n in row), "counts")
            tp, fp, fn, tn = row
            check(tp + fn == reference[0] + reference[2] and fp + tn == reference[1] + reference[3], "labels")
            check(status == "ok" or (isinstance(status, str) and tp + fp == 0), "status")
        check(run["scores"] == score(run, archived["languages"], set(dev)), "scores")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--corpus", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        data = json.loads(args.verify.read_bytes())
    elif args.spider and args.baseline and args.corpus and args.output:
        data = measure(args)
    else:
        parser.error("pass --spider, --baseline, --corpus and --output or --verify RESULT")
    verify(data)
    if not args.verify:
        args.output.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    for key, run in data["runs"].items():
        print(key, run["scores"]["all"], round(run["elapsed_ns"] / 1e9, 3), "seconds")


if __name__ == "__main__":
    main()
