"""Compare two trusted Spider binaries on HTML references and positional paths."""

import argparse
import json
import platform
import subprocess
from hashlib import sha256
from html.entities import html5
from pathlib import Path
from tempfile import TemporaryDirectory

from lxml import etree, html

# All 106 legacy names with and without a semicolon, plus all 2,125
# semicolon-terminated HTML names. Padding avoids projection trim effects.
SUFFIXES = ("x", "4", "=", " ", ":", "Ñ", "-", "it;", "#", "!")
EXAMPLES = (
    "X&region=US&currency=USD&timeslot=3",
    "X&amp;region=US",
    "X&#38;region=US",
    "X&REG=us&AMP=6&century=19",
    "X&reg;ion=US",
    "X®ion=US",
    "X&notin;Y",
    "X&notit;Y",
    "X&gt=2&lt=10",
    "X&amp;copy=2&copy;Z",
)
FRAGMENTS = (
    '<div><span class="price">30</span><div><span>10</span></div></div>',
    "<div><span>One</span><div><span>Two</span></div></div>"
    "<div><span>Three</span><div><span>Four</span></div></div>",
    "<article><article><h2>Inner</h2></article><h2>Outer</h2></article>",
    "<ul><li>1<ul><li>2</li></ul></li><li>3</li></ul>",
    "<div>left</div><section>first</section><section>next<section>inside</section></section>",
    "<html><body><main><div>Item</div><div>Price</div></main></body></html>",
    "<!--ad--><section>Links<section>Next</section></section><section>More</section>",
    "<main>Before</main>Middle<main>After</main>",
    "<custom-name><custom-name>Nested</custom-name></custom-name>",
    '<div style="display:none">duplicated</div><div>duplicated</div>',
)


def digest(value):
    return sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def fixtures():
    bare = [name for name in sorted(html5) if not name.endswith(";")]
    full = [name for name in sorted(html5) if name.endswith(";")]
    if (len(bare), len(full)) != (106, 2125):
        raise ValueError("unexpected HTML reference table")
    cases = [f"X&{name}{suffix}Z" for name in bare for suffix in SUFFIXES]
    cases.extend(f"X&{name}Z" for name in full)
    cases.extend(EXAMPLES)
    if len(set(cases)) != len(cases):
        raise ValueError("duplicate HTML reference inputs")
    rows = [f'<a title="Paris > Lyon" href="{value}">Go</a>' for value in cases]
    pages = ["<div>🌐\nÖ" + "".join(rows[i : i + 300]) + "</div>" for i in range(0, len(rows), 300)]
    reference = [str(v) for page in pages for v in html.fromstring(page).xpath("//a/@href")]
    if len(reference) != len(cases):
        raise ValueError("lxml returned the wrong number of attributes")
    return pages, reference


def invoke(binary, *args, data=b""):
    return subprocess.run([binary, *args], input=data, capture_output=True, check=True, timeout=15).stdout


def compare(expected, actual):
    wrong = [i for i, (a, b) in enumerate(zip(expected, actual, strict=True)) if a != b]
    return {
        "matched": len(expected) - len(wrong),
        "wrong": len(wrong),
        "wrong_indices": wrong,
        "actual_sha256": digest(actual),
    }


def attributes(binary, mode, pages, reference):
    selector = "a::attr(href)" if mode == "css" else "//a/@href"
    frames = "".join(json.dumps(page) + "\n" for page in pages).encode()
    output = invoke(binary, "batch", mode, selector, data=frames)
    actual = []
    for line, page in zip(output.splitlines(), pages, strict=True):
        row = json.loads(line)
        if row.get("ok") is not True or len(row["values"]) != page.count("<a "):
            raise ValueError(f"invalid {mode} batch result")
        actual.extend(row["values"])
    return compare(reference, actual)


def paths(binary, mode):
    # Use Spider's HTML serialization on both sides. A path must select
    # precisely one element, even when there are two equal text values.
    with TemporaryDirectory() as work:
        page, plan = Path(work) / "page.html", Path(work) / "query.json"

        def query(step, projection):
            plan.write_text(json.dumps({"steps": [step], "get": projection}), encoding="utf-8")
            return json.loads(invoke(binary, "query", page, "--query", plan))["values"]

        expected, actual = [], []
        for fragment in FRAGMENTS:
            page.write_text(fragment, encoding="utf-8")
            originals = query({"css": "*"}, "html")
            positional = query({"css": "*"}, mode)
            for source, path in zip(originals, positional, strict=True):
                expected.append([source])
                actual.append(query({mode: path}, "html"))
        if len(expected) != 39:
            raise ValueError("unexpected element count")
        return compare(expected, actual)


def measure(binary, pages, reference):
    binary = binary.resolve(strict=True)
    version = invoke(binary, "--version").decode().strip()
    identity = sha256(binary.read_bytes()).hexdigest()
    values = {mode: attributes(binary, mode, pages, reference) for mode in ("css", "xpath")}
    reuse = {mode: paths(binary, mode) for mode in ("css", "xpath")}
    if identity != sha256(binary.read_bytes()).hexdigest():
        raise ValueError("binary changed while running checks")
    return {"version": version, "sha256": identity, "attributes": values, "paths": reuse}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    pages, reference = fixtures()
    report = {
        "python": platform.python_version(),
        "lxml": etree.LXML_VERSION,
        "libxml": etree.LIBXML_VERSION,
        "fixture_sha256": digest([pages, FRAGMENTS]),
        "reference_sha256": digest(reference),
        "values": len(reference),
        "before": measure(args.before, pages, reference),
        "after": measure(args.after, pages, reference),
    }
    print(json.dumps(report, separators=(",", ":")))
    if any(score["wrong"] for group in ("attributes", "paths") for score in report["after"][group].values()):
        raise SystemExit("candidate disagrees with lxml or failed a path round trip")


if __name__ == "__main__":
    main()
