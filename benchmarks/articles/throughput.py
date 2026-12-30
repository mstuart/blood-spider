#!/usr/bin/env python3
"""Measure fresh Spider CLI processes and a warm Trafilatura interpreter."""

import argparse
import json
from pathlib import Path
import platform
from random import Random
from statistics import median
import tempfile
from time import perf_counter_ns

from run import (ARTICLE, TRAFILATURA, RESULTS, REVIEWED, REVIEW, REVISION,
                 binary_info, digest, extract, read_html)

SAVED = Path(__file__).with_name("throughput.json")
REVIEWED_TIMING = SAVED.with_name("reviewed-throughput.json")
ROUNDS = 6
SEED = 501
READERS = [ARTICLE, TRAFILATURA]


def summary(passes, count):
    rates = {}
    for reader in READERS:
        times = [row["ns"][reader] for row in passes]
        rates[reader] = dict(median_ms=round(median(times) / 1e6, 3),
                             pages_per_second=round(count * 1e9 / median(times), 3))
    return rates


def measure(args, quality):
    import trafilatura
    binary = args.spider.resolve()
    ids = quality["ids"]
    full = len(ids) == 181
    if quality["revision"] != REVISION or len(ids) not in (65, 181):
        raise ValueError("unexpected reference corpus")
    if TRAFILATURA not in quality["live"]:
        raise ValueError("recreate the reference file with run.py --trafilatura")
    info = binary_info(binary)
    if info["sha256"] != quality["live"][ARTICLE]["sha256"]:
        raise ValueError("use the Spider executable from the quality run")
    if trafilatura.__version__ != quality["live"][TRAFILATURA]["version"]:
        raise ValueError("install the Trafilatura version from the quality run")

    passes = []
    rng = Random(SEED)
    with tempfile.TemporaryDirectory() as tmp:
        files = []
        size = 0
        for i, key in enumerate(ids):
            path = Path(tmp) / f"{i}.html"
            html, _ = read_html(args.corpus, key, full)
            size += path.write_bytes(html.encode("utf-8"))
            files.append(path)
        for trial in range(ROUNDS + 1):
            indices = list(range(len(ids)))
            rng.shuffle(indices)
            order = READERS if trial % 2 == 0 else READERS[::-1]
            times, signatures = {}, {}
            for method in order:
                outputs = [""] * len(ids)
                issues = {}
                start = perf_counter_ns()
                for index in indices:
                    path = files[index]
                    if method == ARTICLE:
                        outputs[index], status = extract(binary, path)
                        if status != "ok":
                            issues[ids[index]] = status
                    else:
                        html = path.read_bytes().decode("utf-8")
                        outputs[index] = trafilatura.extract(html, include_comments=False) or ""
                times[method] = perf_counter_ns() - start
                signatures[method] = digest(outputs)
                expected = quality["live"][method]
                if signatures[method] != expected["output_sha256"] or issues != expected["failures"]:
                    raise ValueError(f"pass {trial} changed {method} output or exit status")
            passes.append(dict(order=order, ns=times, output_sha256=signatures))
    if binary_info(binary) != info:
        raise ValueError("Spider executable changed during the run")
    return dict(revision=REVISION, python=platform.python_version(), system=platform.system(),
                machine=platform.machine(), spider=info, trafilatura=trafilatura.__version__,
                pages=len(ids), input_bytes=size, seed=SEED, warmup=passes[0], measured=passes[1:],
                results=summary(passes[1:], len(ids)))


def verify(data, quality):
    live = quality["live"]
    if (data["revision"] != quality["revision"] or data["seed"] != SEED or
            data["pages"] != len(quality["ids"]) or len(data["measured"]) != ROUNDS or
            data["input_bytes"] <= 0 or data["trafilatura"] != live[TRAFILATURA]["version"] or
            any(data["spider"][k] != live[ARTICLE][k] for k in ("version", "sha256"))):
        raise ValueError("incorrect timing metadata")
    for trial, row in enumerate([data["warmup"], *data["measured"]]):
        if row["order"] != (READERS if trial % 2 == 0 else READERS[::-1]):
            raise ValueError("incorrect reader order")
        for name in READERS:
            if row["ns"][name] <= 0 or row["output_sha256"][name] != live[name]["output_sha256"]:
                raise ValueError(f"bad sample for {name} on pass {trial}")
    if data["results"] != summary(data["measured"], data["pages"]):
        raise ValueError("incorrect throughput summary")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", nargs="?", type=Path)
    parser.add_argument("--spider", type=Path, default=Path("./spider"))
    parser.add_argument("--quality", type=Path, help="input from run.py --trafilatura")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", action="store_true", help="verify the saved comparison offline")
    parser.add_argument("--reviewed", action="store_true", help="measure or verify the post-review reader")
    parser.add_argument("--current", action="store_true", help="use the paired Spider 0.6 quality run")
    args = parser.parse_args()
    current = SAVED.parents[1] / "quality"
    if args.current:
        if args.reviewed:
            parser.error("choose one quality run")
        args.quality = args.quality or current / "results.json"
    reference = args.quality or (REVIEWED if args.reviewed else RESULTS)
    quality = json.loads(reference.read_text(encoding="utf-8"))
    if args.current:
        quality = quality["articles"]
    review = REVIEW if args.reviewed else None
    if quality.get("review") != review:
        parser.error("select --reviewed only with post-review quality data")
    if args.verify:
        saved = current / "throughput.json" if args.current else (REVIEWED_TIMING if args.reviewed else SAVED)
        data = json.loads(saved.read_text(encoding="utf-8"))
        if data.get("review") != review:
            raise ValueError("incorrect timing provenance")
        verify(data, quality)
        print(f"Verified {saved.name} and output digests")
        return
    if not args.corpus:
        parser.error("provide a corpus path")
    if args.output and args.output.resolve() == SAVED.resolve():
        parser.error("preserve the first-pass timings and write to a separate file")
    data = measure(args, quality)
    if args.reviewed:
        data["review"] = REVIEW
    verify(data, quality)
    print(json.dumps(data["results"], indent=2))
    if args.output:
        args.output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
