"""Freeze, measure or verify the offline academic comparison in PROTOCOL.md."""

import argparse
import json
import os
import platform
import subprocess
import sys
from collections import Counter
from importlib.metadata import version
from math import fsum
from pathlib import Path
from random import Random
from statistics import mean
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from daniel.audit_sites import commitment
from regions import experiment
from webmain.run import counts, digest, engine, f1, require

FROZEN = HERE / "freeze.json"
BINARY = "97f0d5c223c2268a2c99ab74aaa4bb7bc9603086984cf7645ba478bf5b4067e3"
RELEASE = "0.58.0"
PYTHON = "3.12.14"
READERS = ("spider", "trafilatura")
STATUSES = (*experiment.STATUSES, "no_tokens")
FLAGS = ["--markdown", "--large-file"]
SEED = 5901
DRAWS = 10_000
FILES = (
    "PROTOCOL.md",
    "corpus.py",
    "screen.py",
    "run.py",
    "../ispras/screen.py",
)


def encode(data):
    return (json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def freeze(path, data):
    from legacy_news import corpus
    from technical import compare

    require(data["retained"] and data["summary"]["candidates"] == corpus.COUNT, "empty or incomplete cohort")
    files = set(FILES)
    for name in compare.FILES:
        files.add(os.path.relpath(compare.HERE / name, HERE))
    pins = dict(line.split("==") for line in (HERE / "../articles/requirements.txt").read_text().splitlines())
    pins.update({"markdown-it-py": "4.0.0", "mdurl": "0.1.2"})
    require(pins["trafilatura"] == "2.4.0" and experiment.TIMEOUT == 30, "reader protocol drift")
    return {
        "manifest_sha256": digest(path.read_bytes()),
        "selection": data["summary"],
        "source_sha256": corpus.PIN,
        "files": {name: digest((HERE / name).read_bytes()) for name in files},
        "spider": RELEASE,
        "binary_sha256": BINARY,
        "command": ["prose", "FILE", *FLAGS],
        "peer": "preimport_fork_markdown_no_comments",
        "timeout_seconds": experiment.TIMEOUT,
        "python": PYTHON,
        "target": "linux-x86_64",
        "packages": pins,
        "primary": "site_mean_word_f1_spider_minus_trafilatura",
        "seed": SEED,
        "draws": DRAWS,
    }


def check_readers(binary, pins):
    require(
        sys.platform == "linux"
        and platform.machine() == "x86_64"
        and platform.python_implementation() == "CPython"
        and platform.python_version() == PYTHON,
        "wrong platform or Python",
    )
    for name, pin in pins.items():
        require(version(name) == pin, f"expected {name}=={pin}")
    require(digest(binary.read_bytes()) == BINARY, "wrong Spider binary")
    output = subprocess.check_output([binary, "--version"], timeout=10, text=True)
    require(output.strip() == "spider " + RELEASE, "wrong Spider version")


def observe(name, binary, extract, path, words, md):
    try:
        if name == "trafilatura":
            output = experiment.peer(extract, path)
        else:
            proc = subprocess.run(
                [binary, "prose", path, *FLAGS], capture_output=True, timeout=experiment.TIMEOUT, check=False
            )
            if proc.returncode:
                blank = proc.returncode == 1 and not proc.stdout.strip()
                return counts(words, "", "empty" if blank else "error")
            output = proc.stdout.decode()
    except subprocess.TimeoutExpired:
        return counts(words, "", "timeout")
    except (subprocess.CalledProcessError, UnicodeError):
        return counts(words, "", "error")
    if not output.strip():
        return counts(words, "", "empty")
    try:
        row = counts(words, output, "ok", md)
    except (ValueError, RecursionError):
        return counts(words, "", "error")
    if not row[0]:
        row[3] = "no_tokens"
    return row


def validate(row, size):
    length, hit, quad, status, sha = row
    require(all(type(n) is int and n >= 0 for n in (length, hit, quad)), "invalid counts")
    shorter = min(size, length)
    require(
        hit <= shorter and quad <= min(hit, max(0, shorter - 3)) and (not quad or hit >= 4),
        "impossible overlap",
    )
    require(status in STATUSES and experiment.SHA.fullmatch(sha), "invalid status or digest")
    require((status == "ok") == (length > 0), "inconsistent token count")
    require((status in ("ok", "no_tokens")) == (sha != digest("")), "inconsistent output digest")


def interval(points):
    rng = Random(SEED)
    n = len(points)
    draws = sorted(fsum(rng.choices(points, k=n)) / n for _ in range(DRAWS))
    return [draws[249], draws[9749]]


def summarize(rows, cohort):
    require(rows and rows.keys() == cohort.keys(), "missing or extra page")
    for key, page in rows.items():
        require(page.keys() == set(READERS), "missing or extra reader")
        for row in page.values():
            validate(row, cohort[key][5])

    readers = {}
    for name in READERS:
        statuses = Counter(page[name][3] for page in rows.values())
        readers[name] = {
            "statuses": {s: statuses[s] for s in STATUSES},
            "zero_tokens": len(rows) - statuses["ok"],
        }
    paired = {}
    for n, metric in ((1, "word_f1"), (4, "four_f1")):
        values = {}
        for name in READERS:
            scores = {k: f1(page[name], cohort[k][5], n) for k, page in rows.items()}
            readers[name][metric] = {
                "page_mean": mean(scores.values()),
                "site_mean": mean(experiment.sites(scores, cohort)),
            }
            values[name] = scores
        differences = {k: values["spider"][k] - values["trafilatura"][k] for k in rows}
        points = experiment.sites(differences, cohort)
        delta = differences.values()
        paired[metric] = {
            "site_difference": mean(points),
            "paired95": interval(points),
            "page_difference": mean(delta),
            "better": sum(d > 0 for d in delta),
            "tied": sum(d == 0 for d in delta),
            "worse": sum(d < 0 for d in delta),
        }
    return {
        "pages": len(rows),
        "sites": len({v[0] for v in cohort.values()}),
        "readers": readers,
        "spider_minus_trafilatura": paired,
    }


def report(rows, cohort, frozen):
    return {
        "freeze_sha256": digest(frozen),
        "rows_sha256": commitment(rows),
        "rows": rows,
        "summary": summarize(rows, cohort),
    }


def verify(raw, cohort, frozen):
    saved = json.loads(raw, object_pairs_hook=experiment.unique)
    require(encode(report(saved["rows"], cohort, frozen)) == raw, "report or freeze drift")
    return saved


def measure(binary, source, data):
    from legacy_news import corpus, screen
    from trafilatura import extract

    rows = {}
    md = engine()
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for key, html, words in screen.inputs(corpus.pages(source), data):
            path.write_bytes(html.encode())
            rows[key] = {name: observe(name, binary, extract, path, words, md) for name in READERS}
    require(digest(binary.read_bytes()) == BINARY, "reader changed during measurement")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--select", action="store_true")
    for flag in ("measure", "verify", "replay"):
        mode.add_argument("--" + flag, type=Path, metavar="REPORT")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--binary", type=Path)
    args = parser.parse_args()
    live = bool(args.measure or args.replay)
    if bool(args.binary) != live or bool(args.source) != live:
        parser.error("provide --source and --binary only for measurement or replay")
    path = args.measure or args.verify or args.replay
    for private in (args.manifest, path):
        if private and private.resolve().is_relative_to(HERE.parents[1]):
            parser.error("keep the private manifest and report outside the checkout")

    from legacy_news import screen

    data = screen.load(args.manifest)
    plan = freeze(args.manifest, data)
    frozen = encode(plan)
    if args.select:
        sys.stdout.buffer.write(frozen)
        return
    require(FROZEN.read_bytes() == frozen, "freeze drift")
    cohort = data["retained"]
    if args.measure:
        require(not path.exists(), "provide a new report path")
    else:
        raw = path.read_bytes()
        saved = verify(raw, cohort, frozen)
    if live:
        binary = args.binary.resolve(strict=True)
        check_readers(binary, plan["packages"])
        rows = measure(binary, args.source, data)
        require(encode(freeze(args.manifest, data)) == frozen == FROZEN.read_bytes(), "freeze changed")
        current = report(rows, cohort, frozen)
        if args.replay:
            require(encode(current) == raw, "reader status, count or output digest changed")
        else:
            saved = current
            raw = encode(saved)
            with open(path, "xb", opener=lambda file, flags: os.open(file, flags, 0o600)) as output:
                output.write(raw)
    sys.stdout.buffer.write(encode({"report_sha256": digest(raw), **saved["summary"]}))


if __name__ == "__main__":
    main()
