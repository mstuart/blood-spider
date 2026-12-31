"""Compare both prose modes with frozen DAnIEL results on known development pages."""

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
sys.path.insert(0, str(HERE))
import development as dev
import experiment as first
from audit_sites import commitment, digest, require
from webmain.run import counts, engine

MODES = {"text": ["--large-file"], "markdown": ["--large-file", "--markdown"]}
PACKAGES = {"lxml": "6.2.1", "markdown-it-py": "4.0.0", "mdurl": "0.1.2"}


def observe(exe, path, mode, gold, md):
    try:
        run = subprocess.run(
            [exe, "prose", path, *MODES[mode]],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=first.TIMEOUT,
        )
        if run.returncode:
            empty = run.returncode == 1 and not run.stdout.strip()
            return counts(gold, "", "empty" if empty else "error")
        text = run.stdout.decode("utf-8")
    except subprocess.TimeoutExpired:
        return counts(gold, "", "timeout")
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return counts(gold, "", "error")
    if not text.strip():
        return counts(gold, "", "empty")
    if mode == "text":
        return counts(gold, text, "ok")
    try:
        # The locked scorer hashes raw Markdown and counts projected text.
        return counts(gold, text, "ok", md)
    except Exception:  # Keep parser failures in the sample without logging page content.
        return counts(gold, "", "error")


def summarize(rows, cohort, old):
    require(list(rows) == sorted(cohort), "missing, extra or unordered page")
    for row in rows.values():
        require(list(row) == list(MODES), "missing, extra or unordered mode")
        require(all(type(obs) is list and len(obs) == 5 for obs in row.values()), "bad observation")

    readers, paired = {}, {}
    # Put each prose mode in the locked scorer's candidate slot. Its previous
    # slot holds the 0.28 article observations from the original candidate.
    for mode in MODES:
        combined = {
            key: {
                "candidate": row[mode],
                "previous": old[key]["candidate"],
                "trafilatura": old[key]["trafilatura"],
            }
            for key, row in rows.items()
        }
        result = first.summarize(combined, cohort)
        readers[mode] = result["readers"]["candidate"]
        readers["article"] = result["readers"]["previous"]
        readers["trafilatura"] = result["readers"]["trafilatura"]
        paired[mode + "_minus_article"] = result["paired"]["candidate_minus_previous"]
        paired[mode + "_minus_trafilatura"] = result["paired"]["candidate_minus_trafilatura"]
    return {"readers": readers, "paired": paired}


def report(name, binary, rows, cohort, old):
    require(re.fullmatch(r"spider 0\.\d+\.\d+", name), "unexpected CLI version")
    require(re.fullmatch(r"[0-9a-f]{64}", binary), "bad executable digest")
    inputs = {
        "version": name,
        "binary_sha256": binary,
        "baseline_sha256": dev.FIRST,
        "cohort_sha256": first.RESERVE,
        "corpus_tree_sha256": first.audit.TREE,
        "python": first.PYTHON,
        "packages": PACKAGES,
        "prose_flags": MODES,
        "rows": rows,
    }
    return {**inputs, "inputs_sha256": commitment(inputs), "summary": summarize(rows, cohort, old)}


def verify(saved, cohort, old):
    expected = report(saved["version"], saved["binary_sha256"], saved["rows"], cohort, old)
    require(json.dumps(expected, sort_keys=True) == json.dumps(saved, sort_keys=True), "report drift")


def projection():
    require(platform.python_version() == first.PYTHON, f"use Python {first.PYTHON}")
    for package, pin in PACKAGES.items():
        require(version(package) == pin, f"expected {package}=={pin}")
    md = engine()
    # Fail before any reader call if the offline projection or archive is wrong.
    require(counts(["label"], "[label](target)", "ok", md)[:3] == [1, 1, 0], "projection drift")
    return md


def measure(exe, archive, data):
    md = projection()
    pages = first.load_pages(archive, data)
    binary = digest(exe.read_bytes())
    name = subprocess.check_output(
        [exe, "--version"], text=True, timeout=10, stderr=subprocess.DEVNULL
    ).strip()
    require(re.fullmatch(r"spider 0\.\d+\.\d+", name), "unexpected CLI version")
    rows = {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for key in sorted(pages):
            raw, gold = pages[key]
            path.write_bytes(raw)
            rows[key] = {mode: observe(exe, path, mode, gold, md) for mode in MODES}
    require(digest(exe.read_bytes()) == binary, "executable changed during measurement")
    return name, binary, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for option in ("measure", "verify", "replay"):
        modes.add_argument("--" + option, type=Path, metavar="REPORT")
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if bool(args.spider) != bool(args.archive) or bool(args.verify) == bool(args.spider):
        parser.error("provide --spider and --archive only for measurement or replay")
    if args.measure:
        require(not args.measure.exists(), "choose a new output path")
    data, old = dev.baseline()
    cohort = data["retained"]
    if not args.measure:
        raw = (args.verify or args.replay).read_bytes()
        saved = json.loads(raw, object_pairs_hook=first.unique)
        verify(saved, cohort, old)
    if not args.verify:
        name, binary, rows = measure(args.spider.resolve(strict=True), args.archive, data)
        if args.measure:
            saved = report(name, binary, rows, cohort, old)
            first.base.save(args.measure, saved)
        else:
            require(rows == saved["rows"], "page status, counts or output changed")
            print("Matched both modes on all 1,171 pages with", name, binary)
    print(json.dumps(saved["summary"], indent=2))


if __name__ == "__main__":
    main()
