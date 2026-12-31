"""Compare both native readers on the publisher development set."""

import argparse
import json
import platform
import re
import subprocess
import sys
import tarfile
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from publishers import compare
from webmain.run import counts, digest, engine, f1, require

FREEZE = "6f263fb98012ab7bcc6769975d55c145dd1fe9eecf49ca91f89a0aeca96a11ad"
RESULTS = "f244ec6e8788b61c1a1b9aa08a0edc55d3ea8b891ed861ad9ce4a17749359ab5"
COMMANDS = {"article": ["--text"], "markdown": compare.regions.FLAGS}
STATUSES = (*compare.regions.STATUSES, "size", "projection_error")
TIMEOUT = compare.regions.TIMEOUT


def published():
    data = compare.select()
    frozen, _ = compare.check_freeze(compare.protocol(data))
    raw = (HERE / "results.json").read_bytes()
    require(digest(frozen) == FREEZE and digest(raw) == RESULTS, "first comparison changed")
    saved = json.loads(raw, object_pairs_hook=compare.regions.unique)
    compare.verify(saved, data["retained"], frozen)
    return data, saved["rows"]


def validate(row, size):
    require(isinstance(row, list) and len(row) == 5, "invalid row")
    length, hit, quad, status, output = row
    require(all(type(i) is int and i >= 0 for i in (length, hit, quad)), "bad counts")
    require(hit <= min(length, size) and quad <= max(0, hit - 3), "impossible overlap")
    require(status in STATUSES and compare.sha(output), "invalid status or digest")
    if status in ("ok", "projection_error"):
        require(output != digest(""), "missing output")
    if status != "ok":
        require(length == 0, "nonempty failure")


def scores(rows, cohort, n):
    return {k: f1(row, cohort[k][5], n) for k, row in rows.items()}


def difference(current, other, cohort):
    def contrast(n):
        points = {"candidate": scores(current, cohort, n), "other": scores(other, cohort, n)}
        return compare.contrast(points, "other", cohort)

    return {**contrast(1), "four": contrast(4)}


def summarize(current, cohort, baselines):
    words = scores(current, cohort, 1)
    four = scores(current, cohort, 4)
    statuses = Counter(row[3] for row in current.values())
    sites = compare.regions.sites
    return {
        "pages": len(current),
        "sites": len({row[0] for row in cohort.values()}),
        "statuses": {s: statuses[s] for s in STATUSES},
        "zero_tokens": sum(row[0] == 0 for row in current.values()),
        "page_f1": mean(words.values()),
        "page_four": mean(four.values()),
        "site_f1": mean(sites(words, cohort)),
        "site_four": mean(sites(four, cohort)),
        "paired": {"candidate_minus_" + name: difference(current, rows, cohort)
                   for name, rows in baselines.items()},
    }


def column(rows, name):
    return {k: page[name] for k, page in rows.items()}


def report(binary, reader, rows, cohort, frozen):
    require(compare.sha(binary) and re.fullmatch(r"spider \d+\.\d+\.\d+[-+.\w]*", reader),
            "invalid binary identity")
    require(rows and list(rows) == list(frozen) and rows.keys() == cohort.keys(), "page order or membership")
    for key, page in rows.items():
        require(tuple(page) == tuple(COMMANDS), "missing, extra or unordered command")
        for mode, row in page.items():
            validate(row, cohort[key][5])
            require(mode == "markdown" or row[3] != "projection_error", "invalid projection")
    baselines = {
        "spider_037_markdown": column(frozen, "candidate"),
        "trafilatura_markdown": column(frozen, "trafilatura"),
    }
    return {
        "purpose": "publisher development",
        "freeze_sha256": FREEZE,
        "results_sha256": RESULTS,
        "runner_sha256": digest(Path(__file__).read_bytes()),
        "reader": reader,
        "binary_sha256": binary,
        "commands": {mode: [mode, "INPUT", *flags] for mode, flags in COMMANDS.items()},
        "timeout_seconds": TIMEOUT,
        "run_sha256": compare.commitment([binary, reader, rows]),
        "rows": rows,
        "summary": {mode: summarize(column(rows, mode), cohort, baselines) for mode in COMMANDS},
    }


def verify(path, cohort, frozen):
    saved = json.loads(path.read_bytes(), object_pairs_hook=compare.regions.unique)
    expected = report(saved["binary_sha256"], saved["reader"], saved["rows"], cohort, frozen)
    require(compare.commitment(saved) == compare.commitment(expected), "development report drift")
    return saved


def observe(binary, mode, path):
    try:
        proc = subprocess.run([binary, mode, path, *COMMANDS[mode]], capture_output=True, timeout=TIMEOUT)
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


def score(words, status, output, projection):
    if status == "ok":
        if projection is None:
            return counts(words, output.decode(), status)
        try:
            return counts(words, output.decode(), status, projection)
        except Exception:  # Keep the original stdout hash even if Markdown conversion fails.
            status = "projection_error"
    return [0, 0, 0, status, digest(output)]


def html_only(source, cohort):
    # Replay needs only the committed reader inputs, so it can skip HTML and Markdown libraries.
    pages = {}
    prefix = f"article-extraction-dataset-{compare.REVISION}/"
    with tarfile.open(source, "r|gz") as archive:
        for member in archive:
            if not member.name.startswith(prefix):
                continue
            key = digest(member.name[len(prefix):])
            if key in cohort:
                require(key not in pages and member.isfile() and member.size <= 4194304, "invalid input")
                raw = archive.extractfile(member).read()
                require(digest(raw) == cohort[key][2], "input changed")
                pages[key] = raw
    require(pages.keys() == cohort.keys(), "missing inputs")
    return pages


def replay(saved, source, cohort, binary, path):
    pages = html_only(source, cohort)
    for key, page in saved["rows"].items():
        for mode, row in page.items():
            path.write_bytes(pages[key])
            status, output = observe(binary, mode, path)
            expected = "ok" if row[3] == "projection_error" else row[3]
            require(status == expected and digest(output) == row[4], f"reader changed on {key} {mode}")


def measure(source, data, binary, path):
    plan = compare.protocol(data)
    require(platform.python_version() == plan["python"] and platform.python_implementation() == "CPython"
            and sys.platform == "linux" and platform.machine() == "x86_64", "wrong Python or platform")
    for name in ("lxml", "markdown-it-py", "mdurl"):
        require(version(name) == plan["packages"][name], f"wrong {name} version")
    from publishers import screen

    md = engine()
    rows = {}
    for key, html, words in screen.inputs(source, data):
        rows[key] = {}
        for mode in COMMANDS:
            path.write_bytes(html.encode())
            status, output = observe(binary, mode, path)
            rows[key][mode] = score(words, status, output, md if mode == "markdown" else None)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    for flag in ("measure", "verify", "replay"):
        action.add_argument("--" + flag, type=Path, metavar="REPORT")
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--against", type=Path, metavar="EARLIER_REPORT")
    args = parser.parse_args()
    if args.verify:
        if args.source or args.binary:
            parser.error("--verify does not take --source or --binary")
    elif not args.source or not args.binary or args.against:
        parser.error("live runs require --binary and --source only")
    data, frozen = published()
    cohort = data["retained"]
    if args.verify or args.replay:
        saved = verify(args.verify or args.replay, cohort, frozen)
        if args.verify:
            out = saved["summary"]
            if args.against:
                other = verify(args.against, cohort, frozen)
                for mode in COMMANDS:
                    out[mode]["paired"]["candidate_minus_earlier"] = difference(
                        column(saved["rows"], mode), column(other["rows"], mode), cohort)
            print(json.dumps(out, indent=2))
            return
    if args.measure:
        require(not args.measure.exists(), "choose a new report")
    binary = args.binary.resolve(strict=True)
    identity = digest(binary.read_bytes())
    if args.replay:
        require(identity == saved["binary_sha256"], "wrong executable")
    reader = subprocess.check_output([binary, "--version"], stderr=subprocess.DEVNULL, timeout=10).decode().strip()
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        if args.replay:
            require(reader == saved["reader"], "wrong version")
            replay(saved, args.source, cohort, binary, path)
        else:
            rows = measure(args.source, data, binary, path)
    require(identity == digest(binary.read_bytes()), "binary changed during run")
    if args.replay:
        print("Matched native statuses and stdout hashes for both modes on", len(cohort), "pages")
    else:
        now = report(identity, reader, rows, cohort, frozen)
        compare.regions.base.save(args.measure, now)
        print(json.dumps(now["summary"], indent=2))


if __name__ == "__main__":
    main()
