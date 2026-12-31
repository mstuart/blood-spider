"""Measure Spider prose on the publisher development set."""

import argparse
import json
import platform
import re
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from publishers import compare, followup
from webmain.run import digest, engine, require

V037 = "0dedbce4aa696b80eb31174f71cebf7fc0a9f905c5ee2a5c91ab34a2d3dbeac0"
LARGE_ROWS = "ace3f3da4d9e4cbad18ad8314168c2dcdfb47dbd27e39377ab0f864f98ff20b2"
BASELINE = "spider_037_article_large"
MODES = ("text", "markdown")
COMMANDS = {
    "text": ["prose", "INPUT", "--large-file"],
    "markdown": ["prose", "INPUT", "--large-file", "--markdown"],
    BASELINE: ["article", "INPUT", "--large-file", "--text"],
}


def baseline_digest():
    return json.loads(compare.FROZEN.read_bytes())["sha256"]["candidate"]["binary"]


def baselines():
    data, frozen = followup.published()
    path = HERE / "v037.json"
    require(digest(path.read_bytes()) == V037, "Spider 0.37 report changed")
    previous = followup.verify(path, data["retained"], frozen)
    main = followup.column(frozen, "candidate")
    require(followup.column(previous["rows"], "markdown") == main, "0.37 Markdown differs from first run")
    return data, {
        "trafilatura_markdown": followup.column(frozen, "trafilatura"),
        "spider_037_article_default": followup.column(previous["rows"], "article"),
        "spider_037_markdown": main,
    }


def report(identity, rows, cohort, references):
    binary, reader = identity
    require(compare.sha(binary) and re.fullmatch(r"spider \d+\.\d+\.\d+[-+.\w]*", reader), "invalid reader")
    require(rows and list(rows) == list(references["spider_037_markdown"]) and rows.keys() == cohort.keys(),
            "page order or membership changed")
    for key, page in rows.items():
        require(tuple(page) == tuple(COMMANDS), "missing, extra or unordered command")
        for mode, row in page.items():
            followup.validate(row, cohort[key][5])
            require(mode == "markdown" or row[3] != "projection_error", "invalid text status")
    large = followup.column(rows, BASELINE)
    require(compare.commitment(large) == LARGE_ROWS, "Spider 0.37 large-file article baseline changed")
    comparisons = {**references, BASELINE: large}
    return {
        "purpose": "publisher prose development",
        "freeze_sha256": followup.FREEZE,
        "results_sha256": followup.RESULTS,
        "v037_sha256": V037,
        "runner_sha256": digest(Path(__file__).read_bytes()),
        "reader": reader,
        "binary_sha256": binary,
        "baseline_binary_sha256": baseline_digest(),
        "baseline_rows_sha256": LARGE_ROWS,
        "commands": COMMANDS,
        "timeout_seconds": followup.TIMEOUT,
        "run_sha256": compare.commitment([binary, reader, rows]),
        "rows": rows,
        "baseline_summary": followup.summarize(
            large, cohort, {"spider_037_article_default": references["spider_037_article_default"]}),
        "summary": {mode: followup.summarize(followup.column(rows, mode), cohort, comparisons)
                    for mode in MODES},
    }


def verify(path, cohort, references):
    saved = json.loads(path.read_bytes(), object_pairs_hook=compare.regions.unique)
    identity = saved["binary_sha256"], saved["reader"]
    expected = report(identity, saved["rows"], cohort, references)
    require(compare.commitment(saved) == compare.commitment(expected), "prose report changed")
    return saved


def observe(binary, mode, path, raw):
    # Use the same local name for every page. Only the saved HTML reaches Spider.
    path.write_bytes(raw)
    command, _, *flags = COMMANDS[mode]
    try:
        proc = subprocess.run(
            [binary, command, path, *flags], cwd=path.parent, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=followup.TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        return "timeout", exc.stdout or b""
    if proc.returncode == 0:
        try:
            return ("ok" if proc.stdout.decode().strip() else "empty"), proc.stdout
        except UnicodeError:
            return "error", proc.stdout
    if proc.returncode == 1 and not proc.stdout.strip():
        return "empty", proc.stdout
    if re.search(rb"expected a regular file of at most \d+ bytes", proc.stderr):
        return "size", proc.stdout
    return "error", proc.stdout


def measure(source, data, binaries, path):
    plan = compare.protocol(data)
    require(platform.python_version() == plan["python"] and platform.python_implementation() == "CPython"
            and sys.platform == "linux" and platform.machine() == "x86_64", "wrong Python or platform")
    for name in ("lxml", "markdown-it-py", "mdurl"):
        require(version(name) == plan["packages"][name], f"wrong {name} version")
    from publishers import screen

    return collect(screen.inputs(source, data), binaries, path, engine())


def collect(inputs, binaries, path, markdown):
    rows = {}
    for key, html, words in inputs:
        rows[key] = {}
        for mode in COMMANDS:
            status, output = observe(binaries[mode], mode, path, html.encode())
            rows[key][mode] = followup.score(words, status, output, markdown if mode == "markdown" else None)
    return rows


def replay(saved, source, cohort, binaries, path):
    pages = followup.html_only(source, cohort)
    for key, page in saved["rows"].items():
        for mode, row in page.items():
            status, output = observe(binaries[mode], mode, path, pages[key])
            expected = "ok" if row[3] == "projection_error" else row[3]
            require(status == expected and digest(output) == row[4], f"reader changed on {key} {mode}")


def display(saved):
    print(json.dumps({**saved["summary"], BASELINE: saved["baseline_summary"]}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    for flag in ("measure", "verify", "replay"):
        action.add_argument("--" + flag, type=Path, metavar="REPORT")
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--baseline-binary", type=Path, metavar="SPIDER_037")
    parser.add_argument("--against", type=Path, metavar="EARLIER_PROSE_REPORT")
    args = parser.parse_args()
    if args.verify:
        if args.source or args.binary or args.baseline_binary:
            parser.error("--verify takes no reader or source arguments")
    elif not args.source or not args.binary or not args.baseline_binary or args.against:
        parser.error("live runs require --binary, --baseline-binary and --source only")
    data, references = baselines()
    cohort = data["retained"]
    if args.verify or args.replay:
        saved = verify(args.verify or args.replay, cohort, references)
        if args.verify:
            out = saved["summary"]
            if args.against:
                earlier = verify(args.against, cohort, references)
                for mode in MODES:
                    out[mode]["paired"]["candidate_minus_earlier"] = followup.difference(
                        followup.column(saved["rows"], mode), followup.column(earlier["rows"], mode), cohort)
            display(saved)
            return
    if args.measure:
        require(not args.measure.exists(), "choose a new report")
    binary = args.binary.resolve(strict=True)
    baseline = args.baseline_binary.resolve(strict=True)
    require(digest(baseline.read_bytes()) == baseline_digest(), "expected the frozen Spider 0.37.0")
    binaries = {"text": binary, "markdown": binary, BASELINE: baseline}
    identity = digest(binary.read_bytes())
    if args.replay:
        require(identity == saved["binary_sha256"], "wrong executable")
    reader = subprocess.check_output([binary, "--version"], stderr=subprocess.DEVNULL, timeout=10).decode().strip()
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        if args.replay:
            require(reader == saved["reader"], "wrong version")
            replay(saved, args.source, cohort, binaries, path)
        else:
            rows = measure(args.source, data, binaries, path)
    require(identity == digest(binary.read_bytes()) and digest(baseline.read_bytes()) == baseline_digest(),
            "binary changed during run")
    if args.replay:
        print("Matched statuses and stdout hashes for all three commands on", len(cohort), "pages")
    else:
        now = report((identity, reader), rows, cohort, references)
        compare.regions.base.save(args.measure, now)
        display(now)


if __name__ == "__main__":
    main()
