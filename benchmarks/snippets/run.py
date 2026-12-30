#!/usr/bin/env python3
"""Compare article text on Trafilatura's pinned multilingual snippet evaluation."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import platform
from random import Random
import re
from statistics import quantiles
import sys
from urllib.parse import urlsplit
import tempfile

# Share the CLI, timeout, and output hash conventions with the article benchmark.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from articles.run import ARTICLE, TRAFILATURA, binary_info, digest, extract, git

REVISION = "e61339457c096b7efb090dc22ea6fd543a73b4e6"
CORPUS_SHA = "842a8b3a9204009bb3455f9d67056e45d5e57b56ffe81cb76b8210ec31c063e1"
LABEL_COUNTS_SHA = "3e9563b902e1e5aafe314eeb3dec6b9c32cf3f1a447bf230ce8abc93cc1124ce"
RESULTS = Path(__file__).with_name("results.json")
REVIEWED = RESULTS.with_name("reviewed.json")
SPLIT_SHA = "ad1794c6742bc99355626b35c9f4570e39af8b5598e324d85cac1f8781276cdf"
COLUMNS = ["tp", "fp", "fn", "tn"]


def corpus_pages(repo):
    # Read committed data only. The upstream corpus pin covers the labels, chosen
    # paths, and uncompressed bytes in sorted URL order (tests/eval_gate.py).
    def blob(path):
        return git(repo, "cat-file", "blob", f"{REVISION}:tests/{path}")

    raw = blob("evaldata.json")
    cache = set(git(repo, "ls-tree", "-z", "--name-only", f"{REVISION}:tests/cache").decode().split("\0"))
    checksum = sha256(raw)
    pages = []
    for _, item in sorted(json.loads(raw).items()):
        name = item["file"]
        path = ("cache/" if name in cache else "eval/") + name
        data = blob(path)
        if name.endswith(".gz"):
            data = gzip.decompress(data)
        checksum.update(path.encode())
        checksum.update(data)
        pages.append((item, data))
    if checksum.hexdigest() != CORPUS_SHA:
        raise ValueError("upstream corpus fingerprint mismatch")
    return pages


def count(item, canonical_output):
    text = " ".join(canonical_output.split())
    tp, fp = (sum(" ".join(chunk.split()) in text for chunk in item[side])
              for side in ("with", "without"))
    return [tp, fp, len(item["with"]) - tp, len(item["without"]) - fp]


def summarize(rows, statuses):
    tp, fp, fn, tn = map(sum, zip(*rows))
    return dict(pages=len(rows), tp=tp, fp=fp, fn=fn, tn=tn,
                precision=tp / (tp + fp) if tp + fp else 0.,
                recall=tp / (tp + fn), accuracy=(tp + tn) / (tp + fp + fn + tn),
                f1=2 * tp / (2 * tp + fp + fn),
                empty=len(rows) - statuses.count("ok"),
                abstained=statuses.count("abstain"),
                errors=sum(s not in ("ok", "abstain", "empty") for s in statuses))


def report(run, languages):
    counts = Counter(languages)
    groups = [lang if counts[lang] >= 10 else "other" for lang in languages]
    by_lang = {}
    for group in sorted(set(groups)):
        ids = [i for i, g in enumerate(groups) if g == group]
        by_lang[group] = summarize([run["rows"][i] for i in ids], [run["status"][i] for i in ids])
    return dict(all=summarize(run["rows"], run["status"]), by_language=by_lang)


def paired_interval(live):
    """Resample pages in pairs. Each replicate pools snippet counts before scoring."""
    pairs = [(2 * a[0], 2 * a[0] + a[1] + a[2], 2 * b[0], 2 * b[0] + b[1] + b[2])
             for a, b in zip(live[ARTICLE]["rows"], live[TRAFILATURA]["rows"], strict=True)]
    seed, samples = 500, 10000
    rng = Random(seed)
    deltas = []
    for _ in range(samples):
        a, b, c, d = map(sum, zip(*rng.choices(pairs, k=len(pairs))))
        deltas.append(a / b - c / d)
    bounds = quantiles(deltas, n=40, method="inclusive")
    delta = live[ARTICLE]["scores"]["all"]["f1"] - live[TRAFILATURA]["scores"]["all"]["f1"]
    return dict(seed=seed, samples=samples, delta=round(delta, 8),
                low=round(bounds[0], 8), high=round(bounds[-1], 8))


def development_indices(repo):
    raw = git(repo, "cat-file", "blob", f"{REVISION}:tests/evaldata.json")
    selected = []
    for i, url in enumerate(sorted(json.loads(raw))):
        host = urlsplit(url).hostname
        if host and int(sha256(host.encode()).hexdigest()[:8], 16) % 5 < 2:
            selected.append(i)
    return selected


def splits(run, dev):
    result = {}
    for name, keep in (("dev", True), ("test", False)):
        indices = [i for i in range(len(run["rows"])) if (i in dev) == keep]
        result[name] = summarize([run["rows"][i] for i in indices], [run["status"][i] for i in indices])
    return result


def comparison(live, dev, previous):
    def subset(run):
        indices = [i for i in range(len(run["rows"])) if i not in dev]
        return dict(rows=[run["rows"][i] for i in indices], scores={"all": splits(run, dev)["test"]})

    current = subset(live[ARTICLE])
    return {name: paired_interval({ARTICLE: current, TRAFILATURA: subset(other)})
            for name, other in (("first", previous[ARTICLE]), ("trafilatura", live[TRAFILATURA]))}


def measure(args):
    import trafilatura
    from trafilatura.utils import decode_file, normalize_unicode, remove_control_characters

    binary = args.spider.resolve()
    live = {ARTICLE: binary_info(binary), TRAFILATURA: dict(version=trafilatura.__version__)}
    if live[TRAFILATURA]["version"] != "2.4.0":
        raise ValueError("install benchmarks/articles/requirements.txt")
    for run in live.values():
        run.update(rows=[], status=[])
    outputs = {name: [] for name in live}
    languages, transcoded = [], []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.html"
        for i, (item, data) in enumerate(corpus_pages(args.corpus)):
            languages.append(item["lang"])
            # One decoder for both readers. Spider's local file interface requires UTF-8.
            html = decode_file(data)
            utf8 = html.encode()
            if utf8 != data:
                transcoded.append(i)
            path.write_bytes(utf8)
            results = {ARTICLE: extract(binary, path)}
            try:
                text = trafilatura.extract(html, fast=False, include_comments=False,
                                           include_tables=True, include_formatting=False)
                results[TRAFILATURA] = (text or "", "ok" if text is not None else "abstain")
            except Exception as exc:
                results[TRAFILATURA] = ("", type(exc).__name__)
            for name, (text, status) in results.items():
                outputs[name].append(text)
                canonical = normalize_unicode(remove_control_characters(text))
                live[name]["rows"].append(count(item, canonical))
                live[name]["status"].append("empty" if status == "ok" and not canonical.strip() else status)
    if binary_info(binary)["sha256"] != live[ARTICLE]["sha256"]:
        raise ValueError("Spider executable changed during measurement")
    for name, run in live.items():
        run.update(output_sha256=digest(outputs[name]), scores=report(run, languages))
    return dict(revision=REVISION, corpus_sha256=CORPUS_SHA, python=platform.python_version(),
                columns=COLUMNS, languages=languages, transcoded=transcoded, live=live,
                bootstrap=paired_interval(live))


def verify(result, reviewed=False):
    def check(ok, reason):
        if not ok:
            raise ValueError(reason)

    example = {"with": ["One two", "三"], "without": ["one", "extra"]}
    check(count(example, "One\t two\nextra extra") == [1, 1, 1, 1], "snippet matching")
    check(count(example, "") == [0, 0, 2, 2], "empty output")
    check(result["revision"] == REVISION and result["corpus_sha256"] == CORPUS_SHA, "corpus pin")
    langs, live = result["languages"], result["live"]
    check(result["columns"] == COLUMNS and len(langs) == 1018, "layout")
    check(set(live) == {ARTICLE, TRAFILATURA}, "reader set")
    check(live[ARTICLE]["version"] == "spider 0.5.0" and live[TRAFILATURA]["version"] == "2.4.0", "versions")
    check(re.fullmatch("[0-9a-f]{64}", live[ARTICLE]["sha256"]), "binary digest")
    ids = result["transcoded"]
    check(len(ids) == 28 and ids == sorted(set(ids)) and min(ids) >= 0 and max(ids) < len(langs),
          "transcoded pages")
    if reviewed:
        dev = result["dev_indices"]
        check(sha256(json.dumps(dev).encode()).hexdigest() == SPLIT_SHA, "development indices")
        previous = json.loads(RESULTS.read_bytes())["live"]
        check(previous[TRAFILATURA]["rows"] == live[TRAFILATURA]["rows"], "comparison rows")
        check(result["comparison"] == comparison(live, set(dev), previous), "630-page comparisons")
    for name, run in live.items():
        check(re.fullmatch("[0-9a-f]{64}", run["output_sha256"]), f"{name} output digest")
        labels = []
        for lang, row, status in zip(langs, run["rows"], run["status"], strict=True):
            tp, fp, fn, tn = row
            check(all(type(n) is int and n >= 0 for n in row), f"{name} counts")
            check(status == "ok" or tp + fp == 0, f"{name} matches on empty output")
            labels.append([lang, tp + fn, fp + tn])
        check(sha256(json.dumps(labels).encode()).hexdigest() == LABEL_COUNTS_SHA, f"{name} label totals")
        expected = report(run, langs)
        if reviewed:
            expected.update(splits(run, set(dev)))
        check(run["scores"] == expected, f"{name} scores")
    check(result["bootstrap"] == paired_interval(live), "paired interval")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", nargs="?", type=Path)
    parser.add_argument("--spider", type=Path, default=Path("./spider"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", action="store_true", help="recompute the saved scores offline")
    parser.add_argument("--reviewed", action="store_true", help="repeat after reviewing the development subset")
    args = parser.parse_args()
    if args.verify:
        result = json.loads((REVIEWED if args.reviewed else RESULTS).read_bytes())
        verify(result, args.reviewed)
        print("Verified snippet evaluation")
    elif args.corpus:
        result = measure(args)
        if args.reviewed:
            result["dev_indices"] = development_indices(args.corpus)
            dev = set(result["dev_indices"])
            for run in result["live"].values():
                run["scores"].update(splits(run, dev))
            result["comparison"] = comparison(result["live"], dev, json.loads(RESULTS.read_bytes())["live"])
        if args.output:
            data = json.dumps(result, indent=2)
            data = re.sub(r"\[\s+(\d+),\s+(\d+),\s+(\d+),\s+(\d+)\s+\]", r"[\1, \2, \3, \4]", data)
            args.output.write_text(data + "\n", encoding="utf-8")
    else:
        parser.error("pass the Trafilatura repository path or --verify")
    for name, run in result["live"].items():
        print(name, run["version"], run["scores"]["all"])
    print("Spider minus Trafilatura F1, paired 95% interval", result["bootstrap"])


if __name__ == "__main__":
    main()
