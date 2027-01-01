"""Compare two trusted CLIs on generated select markup, or --verify a saved JSON report."""

import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sections


def fixtures():
    # HTML optional tags (§13.1.2.4). A new optgroup ends a preceding option
    # and its group, if any. At the end of the parent both tags may be omitted.
    # Declare the intended children independently of all four readers.
    trees = ["Oak", "Pine", "Ash", "Elm"]
    pages = [
        ("omitted-both",
         "<select><optgroup label=A><option>Oak<option>Pine<optgroup label=B><option>Ash<option>Elm</select>",
         ["A", "B"], trees, []),
        ("omitted-groups",
         "<select><optgroup label=A><option>Oak</option><optgroup label=B><option>Ash</option></select>",
         ["A", "B"], ["Oak", "Ash"], []),
        ("leading-option",
         "<select><option>All<optgroup label=A><option>Oak<option>Pine"
         "<optgroup label=B><option>Ash<option>Elm</select>",
         ["A", "B"], trees, ["All"]),
        ("groups-closed",
         "<select><optgroup label=A><option>Oak<option>Pine</optgroup>"
         "<optgroup label=B><option>Ash<option>Elm</optgroup></select>",
         ["A", "B"], trees, []),
        ("mixed",
         "<select><option>All<optgroup label=A><option>Oak<option>Pine"
         "<optgroup label=B><option>Ash</option><optgroup label=C><option>Elm</select>",
         ["A", "B", "C"], trees, ["All"]),
        ("fully-closed",
         "<select><optgroup label=A><option>Oak</option><option>Pine</option></optgroup>"
         "<optgroup label=B><option>Ash</option><option>Elm</option></optgroup></select>",
         ["A", "B"], trees, []),
    ]
    for name, page, labels, grouped, leading in pages:
        probes = [
            ("labels", "select > optgroup::attr(label)", "//select/optgroup/@label", labels),
            ("grouped", "select > optgroup > option", "//select/optgroup/option", grouped),
            ("direct", "select > option", "//select/option", leading),
            ("all", "option", "//option", leading + grouped),
        ]
        for probe, css, xpath, expected in probes:
            yield dict(id=f"{name}-{probe}", page=page, css=css, xpath=xpath, expected=expected)


def summary(rows, results):
    scores = sections.compare_rows(rows, results)
    for run in sections.RUNS:
        for peer in ("cheerio", "lxml"):
            pairs = zip(results[run], results[peer], strict=True)
            scores["scores"][run][f"differs_from_{peer}"] = sum(a != b for a, b in pairs)
    scores["selector_disagreements"] = {}
    for build, mode in product(sections.BUILDS, sections.MODES):
        key = f"{build}.{mode}"
        scores["selector_disagreements"][key] = [
            row["id"] for row, css, xpath in zip(rows, results[key + ".css"], results[key + ".xpath"], strict=True)
            if css != xpath
        ]
    return scores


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
        print("Verified optgroup fixtures, outputs and comparison counts")
    elif not args.verify and args.previous and args.candidate:
        binaries = {key: getattr(args, key).resolve(strict=True) for key in sections.BUILDS}
        print(sections.encoded(measure(binaries)).decode())
    else:
        parser.error("provide previous and candidate binaries, or --verify PATH")


if __name__ == "__main__":
    main()
