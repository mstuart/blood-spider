"""Offline accuracy of Readeck's Go Readability on the 388 known article pages.

Linux measurement: --go PATH --corpus WebMainBench_545.jsonl --measure NEW
Standard-library verification: --verify REPORT
Use the static Linux amd64 driver built as documented in
../snippets/readers/readability-go/README.md. There is no timing measurement.
"""

import argparse
import json
import os
import subprocess
import sys
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import protocol as p
from run import counts, digest, engine, f1, plain, require, tokens

DRIVER = HERE.parent / "snippets/readers/readability-go"
SLOTS = 1018
BINARY = "7c6cb8006f5b2be1fbeef500beb82e5144e7a6b343b57d0bd471eec379db5ceb"
REPORT = "894dd55376d9a4c06e8606456af35051179288d8e9af6731f5c06561c97b47f1"
PACKAGES = {"lxml": "6.2.1", "markdown-it-py": "4.0.0", "mdurl": "0.1.2"}


def checked(outputs, issues, size):
    require(len(outputs) == SLOTS and all(type(s) is str for s in outputs), "bad Go output")
    require(set(issues) == {"empty", "errors"} and type(issues["errors"]) is dict, "bad Go issues")
    empty = [i for i, s in enumerate(outputs) if not s.strip()]
    errors = issues["errors"]
    require(issues["empty"] == empty and set(errors) <= {str(i) for i in empty}, "inconsistent Go issues")
    require(all(not s.strip() for s in outputs[size:]), "nonempty padding")
    # Never persist the parser's diagnostics. They can include page text.
    for i in range(size):
        status = "error" if str(i) in errors else "empty" if i in empty else "ok"
        yield (outputs[i] if status == "ok" else ""), status


def extract(binary, sources):
    require(digest(binary.read_bytes()) == BINARY, "unexpected Go driver")
    # The existing driver requires 1,018 numbered UTF-8 files. Keep the
    # real inputs in anonymous memory and fill unused slots with empty files.
    with TemporaryDirectory() as folder, ExitStack() as stack:
        directory = Path(folder)
        descriptors = []
        for i, source in enumerate(sources):
            fd = os.memfd_create("article")
            stack.callback(os.close, fd)
            with os.fdopen(fd, "wb", closefd=False) as stream:
                stream.write(source.encode())
            (directory / f"{i}.html").symlink_to(f"/proc/self/fd/{fd}")
            descriptors.append(fd)
        size = len(descriptors)
        require(0 < size <= SLOTS, "invalid page count")
        for i in range(size, SLOTS):
            (directory / f"{i}.html").touch()
        issues = directory / "issues.json"
        raw = subprocess.check_output([binary, directory, issues], pass_fds=descriptors,
                                      env={**os.environ, "GOMAXPROCS": "1"},
                                      stderr=subprocess.DEVNULL, timeout=300)
        require(digest(binary.read_bytes()) == BINARY, "driver changed")
        return list(checked(json.loads(raw), json.loads(issues.read_bytes(), object_pairs_hook=p.unique), size))


def measure(binary, path):
    require(sys.platform == "linux" and sys.version_info[:2] == (3, 12), "use Linux and Python 3.12")
    for name, pin in PACKAGES.items():
        require(version(name) == pin, f"expected {name}=={pin}")
    cohort, previous, ids, corpus = p.inputs()
    pages = p.prospective.load_pages(path.read_bytes(), cohort, ids, corpus)
    keys = p.page_order(cohort, 0)
    results = extract(binary, (pages[k][0] for k in keys))
    md = engine()
    rows = {}
    for key, (output, status) in zip(keys, results, strict=True):
        gold = tokens(plain(pages[key][1], md))
        require(len(gold) == previous[key]["words"], "reference drift")
        # RenderText already returned plain text. Only project the gold Markdown.
        rows[key] = counts(gold, output, status)[:4]
    return report(rows)


def report(rows):
    cohort, previous, _, corpus = p.inputs()
    keys = p.page_order(cohort, 0)
    require(list(rows) == keys, "missing, extra or reordered pages")
    for key, row in rows.items():
        require(type(row) is list and len(row) == 4, "invalid count row")
        length, hits, four, status = row
        require(all(type(v) is int and v >= 0 for v in row[:3]), "invalid counts")
        require(hits <= min(length, previous[key]["words"]) and four <= max(0, hits - 3), "impossible hits")
        require(status in ("ok", "empty", "error") and (status == "ok" or length == 0), "invalid status")
    summary = dict(pages=len(keys), sites=len({cohort[k][0] for k in keys}),
                   word_f1=mean(f1(rows[k], previous[k]["words"], 1) for k in keys),
                   four_f1=mean(f1(rows[k], previous[k]["words"], 4) for k in keys),
                   zero_tokens=sum(row[0] == 0 for row in rows.values()),
                   statuses={s: sum(r[3] == s for r in rows.values()) for s in ("ok", "empty", "error")})
    return dict(module="codeberg.org/readeck/go-readability/v2@v2.1.3", go="1.27.5", binary_sha256=BINARY,
                driver_sha256={f: digest((DRIVER / f).read_bytes()) for f in ("main.go", "go.mod", "go.sum")},
                packages=PACKAGES, corpus_sha256=corpus, inputs_sha256=p.fingerprint([[k, *cohort[k]] for k in keys]),
                columns=["words", "word_hits", "four_hits", "status"], rows_sha256=p.fingerprint(rows),
                rows=rows, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--measure", type=Path)
    mode.add_argument("--verify", type=Path)
    cli.add_argument("--go", type=Path)
    cli.add_argument("--corpus", type=Path)
    args = cli.parse_args()
    if bool(args.measure) != bool(args.go) or bool(args.measure) != bool(args.corpus):
        cli.error("--go and --corpus are required only for measurement")
    if args.measure:
        require(not args.measure.exists(), "use a new report path")
        data = measure(args.go.resolve(strict=True), args.corpus)
        p.prospective.save(args.measure, data)
    else:
        raw = args.verify.read_bytes()
        require(digest(raw) == REPORT, "wrong Go report checksum")
        data = json.loads(raw, object_pairs_hook=p.unique)
        require(p.canonical(data) == p.canonical(report(data["rows"])), "Go report drift")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
