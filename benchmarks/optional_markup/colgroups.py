"""Compare two trusted CLIs on column groups, or --verify a saved JSON report."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sections
from optgroups import summary


def fixtures():
    first, second, end = "<colgroup id=item><col>", "<colgroup id=price><col>", "</colgroup>"
    head = "<thead><tr><th>Route<th>Fare"
    body = "<tbody><tr><td>Bus<td>21<tr><td>Rail<td>25"
    foot = "<tfoot><tr><td>Total<td>46"
    inner = "<table><colgroup id=inner><col><tbody><tr><td>Local<td>7</table>"
    # The four combinations of group endings have identical intended children.
    # Closing only the second group leaves the header in the tail to be moved.
    for case, columns, content in (
        ("omitted", first + second, head + body + foot),
        ("first-closed", first + end + second, head + body + foot),
        ("second-closed", first + second + end, head + body + foot),
        ("both-closed", first + end + second + end, head + body + foot),
        ("body", first, body),
        ("footer", first, foot),
        ("direct", first, body.removeprefix("<tbody>")),
        ("nested", first, body.replace("Bus", "Bus" + inner)),
    ):
        page = f"<table>{columns}{content}</table>"
        ids = ["item", "inner"] if case == "nested" else ["item", "price"] if second in columns else ["item"]
        probes = [("groups", "table > colgroup::attr(id)", "//table/colgroup/@id", ids)]
        if head in content:
            probes.append(("head", "table > thead > tr > th:last-child", "//table/thead/tr/th[last()]", ["Fare"]))
        if "<tbody>" in content:
            values = ["7", "21", "25"] if case == "nested" else ["21", "25"]
            probes.append(("body", "table > tbody > tr > td:last-child", "//table/tbody/tr/td[last()]", values))
        if foot in content:
            probes.append(("foot", "table > tfoot > tr > td:last-child", "//table/tfoot/tr/td[last()]", ["46"]))
        if case == "direct":
            # Cheerio/parse5 inserts a tbody. Spider keeps the original direct rows.
            probes.append(("direct", "table > tr > td:last-child", "//table/tr/td[last()]", ["21", "25"]))
        if case == "nested":
            probes.append(("inner", "td > table > tbody > tr > td:last-child", "//td/table/tbody/tr/td[last()]", ["7"]))
        for name, css, xpath, expected in probes:
            yield dict(id=f"{case}-{name}", page=page, css=css, xpath=xpath, expected=expected)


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
        print("Verified column group fixtures, outputs and comparison counts")
    elif not args.verify and args.previous and args.candidate:
        binaries = {key: getattr(args, key).resolve(strict=True) for key in sections.BUILDS}
        print(sections.encoded(measure(binaries)).decode())
    else:
        parser.error("provide previous and candidate binaries, or --verify PATH")


if __name__ == "__main__":
    main()
