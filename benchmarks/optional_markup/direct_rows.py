"""Compare two trusted CLIs on direct table rows, or --verify a JSON report."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sections
from optgroups import summary


def fixtures():
    # Spider and lxml retain direct rows. Cheerio/parse5 inserts a tbody,
    # so only the direct probe depends on that choice of tree. Mark the
    # authored tbody to distinguish it from the implicit one.
    inner = "<table><tr><td>Leaf<td><b>7</b><tfoot><tr><td>Tax<td><b>1</b></table>"
    for tag, start, css, xpath, label in (
        ("tfoot", "<tfoot>", "tfoot", "tfoot", "Total"),
        ("tbody", "<tbody id=more>", "tbody#more", 'tbody[@id="more"]', "Ash"),
    ):
        for case in ("omitted", "cells", "explicit", "nested"):
            nested = case == "nested"
            cell = "</td>" if case in ("cells", "explicit") else ""
            row = "</tr>" if case == "explicit" else ""
            end = f"</{tag}>" if case == "explicit" else ""
            page = (f"<table><tr><td>Oak{inner if nested else ''}{cell}<td><b>10</b>{cell}{row}"
                    f"<tr><td>Pine{cell}<td><b>20</b>{cell}{row}"
                    f"{start}<tr><td>{label}{cell}<td><b>30</b>{cell}{row}{end}</table>")
            probes = [
                ("direct", "table > tr", "//table/tr", ["7", "10", "20"] if nested else ["10", "20"]),
                ("section", f"table > {css} > tr", f"//table/{xpath}/tr",
                 ["1", "30"] if nested and tag == "tfoot" else ["30"]),
                ("all", "tr", "//tr", ["7", "1", "10", "20", "30"] if nested else ["10", "20", "30"]),
            ]
            if nested:
                probes.append(("inner", "td > table > tfoot > tr", "//td/table/tfoot/tr", ["1"]))
            for name, selector, path, expected in probes:
                yield dict(id=f"{tag}-{case}-{name}", page=page, css=selector + " > td:nth-child(2)",
                           xpath=path + "/td[2]", expected=expected)


def verify(report):
    rows = list(fixtures())
    sections.verify_source(report, rows)
    if sections.encoded(report["summary"]) != sections.encoded(summary(rows, report["results"])):
        raise ValueError("summary disagrees with recorded outputs")


def measure(binaries):
    rows = list(fixtures())
    builds, versions, results = sections.collect_runs(binaries, rows)
    sections.check_binaries(binaries, builds)
    report = dict(builds=builds, versions=versions, fixtures=rows, results=results)
    report["sha256"] = sha256(sections.encoded(report)).hexdigest()
    report["summary"] = summary(rows, results)
    verify(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path, nargs="?")
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify and not (args.previous or args.candidate):
        verify(json.loads(args.verify.read_bytes()))
        print("Verified direct row fixtures, outputs and comparison counts")
    elif not args.verify and args.previous and args.candidate:
        binaries = {key: getattr(args, key).resolve(strict=True) for key in sections.BUILDS}
        print(sections.encoded(measure(binaries)).decode())
    else:
        parser.error("provide previous and candidate binaries, or --verify PATH")


if __name__ == "__main__":
    main()
