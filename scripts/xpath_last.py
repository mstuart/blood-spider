"""Compare native XPath predicate order with lxml and exercise Spider's text budget."""

from itertools import product
import json
from pathlib import Path
import subprocess
import sys

from lxml import html


PAGES = [
    """<main><ul><li id="m"></li><li id="e" title=""></li>
    <li id="s" title="sold">x<b>y</b>sold</li></ul>
    <ul><li id="w" title=" "> </li><li id="t" title=" x ">sold</li><li id="n">x</li></ul></main>""",
    """<main><ul><li id="r" title> </li><li id="q" title="a&#9;b"></li>
    <li id="a" title="">x</li></ul></main>""",
]


def expressions():
    for source in ("@title", "text()", "normalize-space(@title)", "normalize-space(text())", "."):
        predicates = [
            source, f"{source}!=''", f"{source}=''", f"{source}!='sold'",
            f"contains({source},'')", f"starts-with({source},'')",
        ]
        for predicate, negate in product(predicates, (False, True)):
            test = f"[not({predicate})]" if negate else f"[{predicate}]"
            for step in (test, "[last()]" + test, test + "[1]"):
                yield f"//li{step}/@id"


def compare(binary, pages, queries, limited=()):
    roots = [html.fromstring(page) for page in pages]
    frames = "".join(json.dumps(page) + "\n" for page in pages)
    checks = 0
    for query in queries:
        result = subprocess.run(
            [binary, "batch", "xpath", query], input=frames, timeout=10, capture_output=True, encoding="utf-8"
        )
        assert result.returncode == int(bool(limited)), (query, result.returncode, result.stderr)
        replies = [json.loads(line) for line in result.stdout.splitlines()]
        assert len(replies) == len(roots), (query, len(replies))
        for i, (root, reply) in enumerate(zip(roots, replies)):
            if i in limited:
                assert reply == {"ok": False, "error": "limit"}, (query, i, reply)
            else:
                expected = root.xpath(query)
                assert reply == {"ok": True, "values": expected}, (query, i, expected, reply)
                checks += 1
    return checks


def check_budget(binary):
    # Every parent has two sections. Reading the nested one at every level
    # costs at least 80 * 240,000 bytes. The short siblings cost 160 in total.
    labels = [f'<section id="s{i}">ok</section>' for i in range(80)]
    nested = "<p>" + "a" * 240_000 + "</p>"
    short_last = "<div><section>" * len(labels) + nested + "".join(
        f"</section>{label}</div>" for label in labels
    )
    large_last = "".join(f"<div>{label}<section>" for label in labels) + nested + "</section></div>" * len(labels)
    pages = [large_last, short_last]
    text = "[normalize-space(.)='ok']"
    compare(binary, pages, [f"//section{text}[last()]/@id"], limited=(0, 1))
    queries = [f"//section{position}{text}/@id" for position in ("[2]", "[last()]")]
    return compare(binary, pages, queries, limited=(0,))


if __name__ == "__main__":
    executable = Path(sys.argv[1]).resolve(strict=True)
    count = compare(executable, PAGES, expressions())
    print(f"Verified {count} native XPath predicate selections against lxml")
    checks = check_budget(executable)
    print(f"Verified {checks} nested selections against lxml and four text limit rejections")
