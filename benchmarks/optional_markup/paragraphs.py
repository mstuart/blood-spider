"""Compare two trusted CLIs on saved paragraph boundaries, or --verify a JSON report."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sections
from optgroups import summary


# HTML §13.1.2.4. Include the already supported p → p case as a control.
BOUNDARIES = (
    "address article aside blockquote details dialog div dl fieldset figcaption figure footer "
    "form h1 h2 h3 h4 h5 h6 header hgroup hr main menu nav ol p pre search section table ul"
).split()
INLINE = "a br code em span strong".split()


def cases():
    # Declare the intended tree independently of all readers. Give lists and
    # tables real children and keep figcaption last in its figure.
    body = {
        "table": "<tbody><tr><td> 49</td></tr></tbody>",
        "dl": "<dt> Was</dt><dd> 49</dd>",
        "details": "<summary> 49</summary>",
        "hgroup": "<h2> 49</h2>",
        **dict.fromkeys(("menu", "ol", "ul"), "<li> 49</li>"),
    }
    for tag in [*BOUNDARIES, *INLINE, "explicit"]:
        inline = tag in INLINE
        element = "div" if tag == "explicit" else tag
        void = element in ("br", "hr")
        owner = "figure" if element == "figcaption" else "div"
        page = f"<{owner} id=offer><p id=price>29"
        if tag == "explicit":
            page += "</p>"
        page += f"<{element} id=was>"
        if not void:
            page += body.get(element, " 49") + f"</{element}>"
        price = "29"
        whole = "29" if void else "29 Was 49" if element == "dl" else "29 49"
        order = ["price", "was"]
        if owner != "figure":
            page += " each"
            if inline:
                page += "</p>"
                price = whole + " each"
                order = ["price"]
            page += "<span id=ship> 5</span>"
            order.append("ship")
            whole += " each 5"
        # Standards mode matters for a table immediately after a paragraph.
        page = f"<!doctype html><html><head><title>Offer</title></head><body>{page}</{owner}></body></html>"
        yield tag, page, price, order, whole


def fixtures():
    for tag, page, price, order, whole in cases():
        probes = [
            ("price", "#price", '//*[@id="price"]', [price]),
            ("direct", "#offer > #was::attr(id)", '//*[@id="offer"]/*[@id="was"]/@id',
             ["was"] if "was" in order else []),
            ("order", "#offer > *::attr(id)", '//*[@id="offer"]/*/@id', order),
            ("text", "#offer", '//*[@id="offer"]', [whole]),
        ]
        for probe, css, xpath, expected in probes:
            yield dict(id=f"{tag}-{probe}", page=page, css=css, xpath=xpath, expected=expected)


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
        print("Verified paragraph fixtures, outputs and comparison counts")
    elif not args.verify and args.previous and args.candidate:
        binaries = {key: getattr(args, key).resolve(strict=True) for key in sections.BUILDS}
        print(sections.encoded(measure(binaries)).decode())
    else:
        parser.error("provide previous and candidate binaries, or --verify PATH")


if __name__ == "__main__":
    main()
