"""Compare two trusted CLIs on stacked omissions and literal text, or --verify a saved report."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sections
from optgroups import summary


def fixtures():
    # Label explicit trees first. Remove both the paragraph and enclosing
    # optional ends, keeping the same expected sibling order and values.
    for name, page, children, selected, ids, texts, values in (
        ("table", "<table><tbody><tr><td id=a><p>Oak</p></td><td id=b><p>10</p></td></tr>"
                  "<tr><td id=c><p>Pine</p></td><td id=d><p>20</p></td></tr></tbody></table>",
         ("tbody > tr > td", "//tbody/tr/td"), ("tbody > tr > td:nth-child(2)", "//tbody/tr/td[2]"),
         ["a", "b", "c", "d"], ["Oak", "10", "Pine", "20"], ["10", "20"]),
        ("list", "<ul><li id=a><p>Oak</p></li><li id=b><p>Pine</p></li></ul>",
         ("ul > li", "//ul/li"), ("ul > li:nth-child(2)", "//ul/li[2]"),
         ["a", "b"], ["Oak", "Pine"], ["Pine"]),
        ("definitions", "<dl><dt id=a><p>Oak</p></dt><dd id=b><p>10</p></dd><dd id=c><p>11</p></dd>"
                        "<dt id=d><p>Pine</p></dt><dd id=e><p>20</p></dd></dl>",
         ("dl > *", "//dl/*"), ("dl > dd", "//dl/dd"),
         ["a", "b", "c", "d", "e"], ["Oak", "10", "11", "Pine", "20"], ["10", "11", "20"]),
    ):
        omitted = page
        for tag in ("p", "td", "tr", "li", "dt", "dd"):
            omitted = omitted.replace(f"</{tag}>", "")
        for case, markup in (("omitted", omitted), ("explicit", page)):
            for probe, css, xpath, expected in (
                ("order", children[0] + "::attr(id)", children[1] + "/@id", ids),
                ("paragraphs", "p", "//p", texts),
                ("values", *selected, values),
            ):
                yield dict(id=f"{name}-{case}-{probe}", page=markup, css=css, xpath=xpath, expected=expected)

    # RCDATA decodes character references. RAWTEXT keeps them verbatim.
    # Only the div control contains a real inner link and input.
    payload = '<a href="/fake">Ghost &amp; Co</a><input name="fake">'
    for tag in ("textarea", "title", "iframe", "xmp", "noembed", "noframes", "div"):
        holder = f"<{tag} id=sample>{payload}</{tag}>"
        head, body = (holder, "") if tag == "title" else ("", holder)
        page = (f'<!doctype html><html><head>{head}</head><body>{body}'
                '<a href="/live">Live</a><input name=stock></body></html>')
        text = payload
        if tag in ("textarea", "title"):
            text = '<a href="/fake">Ghost & Co</a><input name="fake">'
        elif tag == "div":
            text = "Ghost & Co"
        for probe, css, xpath, expected in (
            ("links", "a::attr(href)", "//a/@href", ["/fake", "/live"] if tag == "div" else ["/live"]),
            ("fields", "input::attr(name)", "//input/@name", ["fake", "stock"] if tag == "div" else ["stock"]),
            ("text", "#sample", '//*[@id="sample"]', [text]),
        ):
            yield dict(id=f"{tag}-{probe}", page=page, css=css, xpath=xpath, expected=expected)


def verify(report):
    rows = list(fixtures())
    if set(report) != {"builds", "versions", "fixtures", "results", "sha256", "summary"}:
        raise ValueError("wrong report fields")
    if set(report["versions"]) != {"python", "node", "cheerio", "parse5", "lxml", "libxml2"}:
        raise ValueError("wrong version fields")
    if any(set(build) != {"version", "sha256"} for build in report["builds"].values()):
        raise ValueError("wrong build fields")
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


def unique_keys(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate JSON key")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path, nargs="?")
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify and not (args.previous or args.candidate):
        verify(json.loads(args.verify.read_bytes(), object_pairs_hook=unique_keys))
        print("Verified omission and literal text fixtures, outputs and comparison counts")
    elif not args.verify and args.previous and args.candidate:
        binaries = {key: getattr(args, key).resolve(strict=True) for key in sections.BUILDS}
        print(sections.encoded(measure(binaries)).decode())
    else:
        parser.error("provide previous and candidate binaries, or --verify PATH")


if __name__ == "__main__":
    main()
