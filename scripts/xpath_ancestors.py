"""Compare native XPath reverse axes with lxml on synthetic nested listings."""

import argparse
from itertools import product
import json
from pathlib import Path
import subprocess

from lxml import html


def pages():
    for nested_first, repeated, hidden_inner in product((False, True), repeat=3):
        marker = ' hidden="hidden"' if hidden_inner else ""
        labels = '<span data-label="x">Buy <b>now</b></span>' * (2 if repeated else 1)
        inner = f'<article id="inner" data-sku="same"{marker}>{labels}<a id="in">Inside</a></article>'
        label = '<span id="plain">Wait</span>'
        children = inner + label if nested_first else label + inner
        yield f"""<html id="doc"><body><main id="root">
            <article id="outer" data-sku="same"><section>{children}</section><a id="out">Outside</a></article>
            <article id="other"><span id="single">Buy now</span><a id="end">End</a></article>
            <aside id="aside"><span id="skip">Wait</span></aside>
        </main></body></html>"""


def expressions():
    for source, axis, step in product(
        ("//span", "//span[@data-label]", "//article", "//span[normalize-space(.)='Buy now']"),
        ("ancestor::article", "ancestor-or-self::*"),
        ("", "[1]", "[2]", "[last()]", "[not(@hidden)][1]", "[1][not(@hidden)]",
         "[@id][last()]", "[last()][@id]", "[contains(.,'Buy')][1]"),
    ):
        yield f"{source}/{axis}{step}/@id"
    for position in ("[1]", "[2]", "[last()]"):
        yield f"(//span[@data-label]/ancestor::article){position}/@id"
        yield f"//span/ancestor::article{position}/a[1]/@id"
        yield f"(//article){position}/ancestor-or-self::article[1]/@id"
        yield f"(//span/ancestor::article/@data-sku){position}"
    yield "//span/ancestor::article/@data-sku"
    yield "//span/ancestor::article[1]/@id | //article/ancestor::main/@id"
    yield "//span/ancestor :: * [2]/ancestor-or-self::*[@id][1]/@id"
    yield "//b/../ancestor::article[1]//a/@id"
    yield "//absent/ancestor-or-self::*/@id"
    # Controls for grouped and parent steps supported by the older binary.
    yield "//span/../@id"
    yield "(//article)[1]/@id"


def compare(binary, documents, baseline=False):
    roots = [html.document_fromstring(doc) for doc in documents]
    frames = "".join(json.dumps(doc) + "\n" for doc in documents)
    checks = matches = rejected = 0
    for query in expressions():
        expected = [{"ok": True, "values": root.xpath(query)} for root in roots]
        result = subprocess.run(
            [binary, "batch", "xpath", query], input=frames, encoding="utf-8",
            capture_output=True, timeout=10,
        )
        checks += len(roots)
        if baseline and result.returncode == 2 and not result.stdout:
            rejected += len(roots)
            continue
        if result.returncode:
            raise RuntimeError((query, result.returncode, result.stderr))
        replies = [json.loads(line) for line in result.stdout.splitlines()]
        for i, (got, wanted) in enumerate(zip(replies, expected, strict=True)):
            if got == wanted:
                matches += 1
            elif not baseline:
                raise ValueError((query, i, wanted, got))
    print(f"{binary}: {matches}/{checks} matched lxml, {rejected} rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spider", type=Path)
    parser.add_argument("--before", type=Path)
    args = parser.parse_args()
    documents = list(pages())
    if args.before:
        compare(args.before.resolve(strict=True), documents, baseline=True)
    compare(args.spider.resolve(strict=True), documents)
