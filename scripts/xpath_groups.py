"""Compare native XPath group filters with lxml using only synthetic HTML."""

from itertools import product
import json
from pathlib import Path
import subprocess
import sys

from lxml import html


def pages():
    # Change the first match, the order of nested parents and which elements
    # contribute attributes. Several owners deliberately share a value.
    for hidden, nested_first, missing in product((False, True), repeat=3):
        marker = " hidden" if hidden else ""
        href = "" if missing else ' href="/a"'
        nested = '<section id="inner"><a id="x" href="/same">East</a></section>'
        first = f'<a id="a" title="x)|y"{marker}{href}>East</a>'
        pair = nested + first if nested_first else first + nested
        yield f"""<html><body><main id="root">
            <section id="outer">{pair}<a id="b" href="/same">West</a></section>
            <section id="other"><a id="c" hidden>East</a><a id="d" href="/end">East</a></section>
            <section id="empty"></section>
        </main></body></html>"""


def expressions():
    for path, position, test in product(
        ["//a", "//section/a[1]", "//a[not(@hidden)]", "//a[last()]", "//a/..", "//absent"],
        ["[1]", "[2]", "[last()]", "[9]"],
        ["", "[not(@hidden)]", "[normalize-space(.)='East']"],
    ):
        yield f"({path}){position}{test}/@id"
        if test:
            yield f"({path}){test}{position}/@id"
    for position in ["[1]", "[2]", "[last()]"]:
        yield f"(//a/@href){position}"
        yield f"(//a){position}/@href"
        yield f"(//a){position}/../@id"
        yield f"(//section){position}//a[last()]/@id"
        yield f"(//a){position}/@id | (//a)[1]/@id"
    yield "( // a [ @ id ] ) [ not(@hidden) ] [ 1 ] / @ id"
    yield "(//a[contains(@title,')|')])[1]/@id"


def compare(binary):
    documents = list(pages())
    roots = [html.document_fromstring(page) for page in documents]
    frames = "".join(json.dumps(page) + "\n" for page in documents)
    checked = 0
    for query in expressions():
        expected = [{"ok": True, "values": root.xpath(query)} for root in roots]
        result = subprocess.run(
            [binary, "batch", "xpath", query], input=frames, timeout=10, capture_output=True, encoding="utf-8"
        )
        assert result.returncode == 0, (query, result.returncode, result.stderr)
        actual = [json.loads(line) for line in result.stdout.splitlines()]
        assert actual == expected, (query, actual, expected)
        checked += len(roots)
    return checked


if __name__ == "__main__":
    count = compare(Path(sys.argv[1]).resolve(strict=True))
    print(f"Verified {count} native XPath grouped selections against lxml")
