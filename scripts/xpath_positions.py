"""Compare sibling positions before and after native XPath predicates with lxml."""

from itertools import product
import json
from pathlib import Path
import subprocess
import sys

from lxml import html

PAGES = [
    """<main><ul><li id="a" hidden>A</li><li id="b">B</li><li id="c">C</li></ul>
    <ul><li id="d">D</li><li id="e" hidden>E</li></ul><ul><li id="f">F</li></ul></main>""",
    """<main><ul><li id="g">A<ul><li id="h">B</li><li id="i" hidden>E</li></ul></li>
    <li id="j" hidden>C</li></ul></main>""",
]


def expressions():
    for prefix, position, suffix in product(
        ["", "[not(@hidden)]", "[@hidden]"],
        ["[1]", "[2]", "[last()]"],
        ["", "[@hidden]", "[not(@hidden)]", "[starts-with(text(),'A')]", "[@id][not(text()='E')]"],
    ):
        yield f"//ul/li{prefix}{position}{suffix}/@id"
    yield "//li[1][@hidden]/@id | //li[last()][not(@hidden)]/@id"
    yield "//ul[1][not(@hidden)]/li[last()][not(@hidden)]/@id"


def compare(binary):
    roots = [html.fromstring(page) for page in PAGES]
    frames = "".join(json.dumps(page) + "\n" for page in PAGES)
    checked = 0
    for query in expressions():
        result = subprocess.run(
            [binary, "batch", "xpath", query], input=frames, timeout=10, capture_output=True, encoding="utf-8"
        )
        assert result.returncode == 0, (query, result.stderr)
        expected = [{"ok": True, "values": root.xpath(query)} for root in roots]
        actual = [json.loads(line) for line in result.stdout.splitlines()]
        assert actual == expected, (query, expected, actual)
        checked += len(roots)
    return checked


if __name__ == "__main__":
    count = compare(Path(sys.argv[1]).resolve(strict=True))
    print(f"Verified {count} native XPath positional selections against lxml")
