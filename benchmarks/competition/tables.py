"""Render each converter's Markdown with cmark-gfm and compare every table cell.

Run with python benchmarks/competition/tables.py ./spider. Timings cover the
whole corpus. Spider includes CLI startup and file I/O per page. markdownify
runs in-process on strings. These timings do not compare engine speed.
"""
import json
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

from time import perf_counter_ns

from bs4 import BeautifulSoup
from cmarkgfm import github_flavored_markdown_to_html
from markdownify import markdownify


# List all expected rows, including the empty GFM header for headerless data.
CASES = {
    "inventory": (
        "<tr><th>Item</th><th>Stock</th></tr><tr><td>Pens</td><td>8</td></tr>"
        "<tr><td>Folders</td><td>3</td></tr>",
        [["Item", "Stock"], ["Pens", "8"], ["Folders", "3"]],
    ),
    "headerless": (
        "<tr><td>Paris</td><td>FR</td></tr><tr><td>Bern</td><td>CH</td></tr>",
        [["", ""], ["Paris", "FR"], ["Bern", "CH"]],
    ),
    "missing_values": (
        "<tr><th>Min</th><th>Avg</th><th>Max</th></tr>"
        "<tr><td>1</td><td></td><td>5</td></tr><tr><td></td><td>2</td><td></td></tr>",
        [["Min", "Avg", "Max"], ["1", "", "5"], ["", "2", ""]],
    ),
    "inline": (
        "<tr><th>City</th><th>Stop</th></tr>"
        "<tr><td><strong>東京</strong></td><td><a href='/s'>A &amp; B</a></td></tr>",
        [["City", "Stop"], ["東京", "A & B"]],
    ),
    "line_break": (
        "<tr><th>Address</th></tr><tr><td>Main St<br>Unit 2</td></tr>",
        [["Address"], ["Main St Unit 2"]],
    ),
    "inline_spacing": (
        "<tr><th>First</th><th>Second</th></tr>"
        "<tr><td><span>New </span><span>York</span></td>"
        "<td><span>San</span><span> Jose</span></td></tr>",
        [["First", "Second"], ["New York", "San Jose"]],
    ),
    "code_break": (
        "<tr><th>Command</th><th>Status</th></tr>"
        "<tr><td><code>git<br>status</code></td><td>OK</td></tr>",
        [["Command", "Status"], ["git status", "OK"]],
    ),
    "hidden_blocks": (
        "<tr><th>Region</th><th>City</th></tr>"
        "<tr><td><pre hidden>old</pre>West</td>"
        "<td><span hidden><table><tr><td>old</td></tr></table></span>Salem</td></tr>",
        [["Region", "City"], ["West", "Salem"]],
    ),
    "trailing_prose": (
        "<tr><td>A</td><td>B</td></tr>",
        [["", ""], ["A", "B"]],
    ),
    "subtotal": (
        "<thead><tr><th>Day</th><th>Units</th></tr></thead>"
        "<tbody><tr><td>Mon</td><td>7</td></tr></tbody>"
        "<tfoot><tr><th>Total</th><td>7</td></tr></tfoot>",
        [["Day", "Units"], ["Mon", "7"], ["Total", "7"]],
    ),
    "literal_pipe": (
        "<tr><th>Choice</th><th>Price</th></tr><tr><td>A|B</td><td>12</td></tr>",
        [["Choice", "Price"], ["A|B", "12"]],
    ),
    "code": (
        "<tr><th>Expression</th><th>Type</th></tr>"
        "<tr><td><code>x | y</code></td><td>int</td></tr>",
        [["Expression", "Type"], ["x | y", "int"]],
    ),
}


def rendered_rows(markdown):
    doc = BeautifulSoup(github_flavored_markdown_to_html(markdown), "html.parser")
    tables = doc.find_all("table")
    if len(tables) != 1:
        return []
    return [[cell.get_text() for cell in row.find_all(["th", "td"])]
            for row in tables[0].find_all("tr")]


def measure(convert, grouped=False):
    samples = []
    failed = set()
    for _ in range(5):
        start = perf_counter_ns()
        outputs = convert() if grouped else {name: convert(name) for name in CASES}
        samples.append(perf_counter_ns() - start)
        for name, markdown in outputs.items():
            if rendered_rows(markdown) != CASES[name][1]:
                failed.add(name)
    return {"passed": len(CASES) - len(failed), "failed": sorted(failed),
            "samples_ns": samples, "median_ms": statistics.median(samples) / 1e6}


def main(executable):
    pages = {name: f"<table>{html}</table>" for name, (html, _) in CASES.items()}
    pages["trailing_prose"] += "<br>More"
    with tempfile.TemporaryDirectory() as directory:
        paths = {name: Path(directory) / f"{name}.html" for name in pages}
        for name, page in pages.items():
            paths[name].write_text(page, encoding="utf-8")

        def spider(name):
            return subprocess.check_output([executable, "markdown", paths[name]],
                                           encoding="utf-8", timeout=10)

        result = {"cases": len(CASES), "spider": measure(spider),
                  "markdownify": measure(lambda name: markdownify(pages[name]))}
        if batch.available(executable):
            result["spider_batch"] = measure(lambda: batch.run(executable, "markdown", pages), True)
        print(json.dumps(result))


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import batch
    main(sys.argv[1])
