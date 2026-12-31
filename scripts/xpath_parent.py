"""Compare native parent steps with lxml on nested and overlapping selections."""

from itertools import product
import json
from pathlib import Path
import subprocess
import sys

from lxml import html


def pages():
    # Vary which parent occurs first in the child matches, whether a parent
    # matches twice, and which sibling survives a trailing predicate.
    for inner_first, repeat, hidden_last in product((False, True), repeat=3):
        label = '<span data-k="/..|">Buy <b>now</b></span>'
        labels = label * (2 if repeat else 1)
        links = ['<a id="x" hidden>Skip</a>', '<a id="y">Order</a>']
        if hidden_last:
            links.reverse()
        inner = f'<section id="in" title="same">{labels}{"".join(links)}</section>'
        children = inner + labels if inner_first else labels + inner
        yield f"""<html><body><main id="root">
            <section id="out" title="same">{children}<a id="z">Order</a></section>
            <section id="other"><span>Wait</span><a id="w">Check</a></section>
            <section><span>Buy now</span><a id="v">Order</a></section>
            <section id="empty"></section>
        </main></body></html>"""


def expressions():
    sources = [
        "//span", "//span[1]", "//span[last()]", "//span[normalize-space(.)='Buy now']",
        "//span[@data-k='/..|']", "//section/*[not(@hidden)]", "//b/..",
    ]
    tails = [
        "/@id", "/@title", "/../@id", "/../../@id", "/a[1]/@id",
        "/a[not(@hidden)][1]/@id", "/a[last()][not(@hidden)]/@id",
        "//a[contains(.,'Order')]/@id", "/*[2]/@id", "/span/../@id",
        "/@id | //section[1]/@id", "/@id | //a/../@id",
    ]
    for source, tail in product(sources, tails):
        yield source + "/.." + tail


def batch(binary, query, frames):
    result = subprocess.run(
        [binary, "batch", "xpath", query], input=frames, timeout=10, capture_output=True, encoding="utf-8"
    )
    assert result.returncode == 0, (query, result.returncode, result.stderr)
    return [json.loads(line) for line in result.stdout.splitlines()]


def compare(binary, documents, queries):
    roots = [html.document_fromstring(page) for page in documents]
    frames = "".join(json.dumps(page) + "\n" for page in documents)
    count = 0
    for query in queries:
        replies = batch(binary, query, frames)
        assert len(replies) == len(roots), (query, len(replies))
        for index, (root, reply) in enumerate(zip(roots, replies)):
            expected = root.xpath(query)
            assert reply == {"ok": True, "values": expected}, (query, index, expected, reply)
            count += 1
    return count


if __name__ == "__main__":
    executable = Path(sys.argv[1]).resolve(strict=True)
    count = compare(executable, list(pages()), expressions())
    print(f"Verified {count} native XPath parent selections against lxml")
