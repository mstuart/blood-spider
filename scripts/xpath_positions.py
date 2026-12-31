"""Compare sibling positions before and after native XPath predicates with lxml."""

from itertools import product
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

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


def compare_removed(binary, directory):
    # Removing the marked subtrees leaves one, two or three adjacent
    # fragments. A retained element or comment still separates text nodes.
    markup = """<main>
        <p id="pair">Pay<i class="ad">skip</i> now</p>
        <p id="three">P<i class="ad">skip</i>ay <i class="ad">skip</i>now</p>
        <p id="plain">Pay now</p><p id="comment">Pay<!-- keep --> now</p>
        <p id="inner">Pay<b>later</b> now</p><p id="empty"><i class="ad">skip</i></p>
        <p id="second">First<b>!</b>Pa<i class="ad">skip</i>y now</p>
        <p id="leading"><b>!</b> Pay<i class="ad">skip</i> now </p>
        <p id="both">Pay<i class="ad">skip</i> now<!-- keep -->Pay<i class="ad">skip</i> now</p>
    </main>"""
    source = directory / "fixture.html"
    source.write_text(markup, encoding="utf-8")
    root = html.fromstring(markup)
    for ad in root.xpath("//*[@class='ad']"):
        ad.drop_tree()
    plan = directory / "plan.json"
    predicates = [
        "text()", "not(text())", "text()='Pay now'", "text()='Pay'", "text()!='Pay now'",
        "not(text()='Pay now')", "normalize-space(text())='Pay now'", "normalize-space(text())=''",
        "starts-with(text(),'Pay n')", "contains(text(),'ay n')", "contains(text(),'')", ".='Pay now'",
    ]
    checks = 0
    for predicate, flags in product(predicates, ([], ["--repair-html"])):
        for step in (f"[{predicate}]", f"[{predicate}][last()]", f"[1][{predicate}]"):
            query = f"//p{step}/@id"
            plan.write_text(json.dumps({"remove": ".ad", "steps": [{"xpath": query}]}))
            result = subprocess.run(
                [binary, "query", source, "--query", plan, *flags], timeout=10, capture_output=True, encoding="utf-8"
            )
            expected = root.xpath(query)
            assert result.returncode == 0, (query, flags, result.stderr)
            assert json.loads(result.stdout) == {"count": len(expected), "values": expected}, (
                query, flags, expected, result.stdout
            )
            checks += 1
    return checks


if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve(strict=True)
    count = compare(binary)
    print(f"Verified {count} native XPath positional selections against lxml")
    with TemporaryDirectory() as tmp:
        count = compare_removed(binary, Path(tmp))
        print(f"Verified {count} native XPath selections after subtree removal against lxml")
