"""Check rendered link metadata against explicit expected values on a local guide."""

import json
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

from cmarkgfm import github_flavored_markdown_to_html as render
from lxml import html
from markdownify import markdownify

source = """<p><a href="/guide" title="Field manual">Guide</a></p>
<p><a href="#map" title="The &quot;Blue&quot; trail">Map</a></p>
<p><a href="/price" title="R&amp;D | annual">Prices</a></p>
<p><a href="/code" title="A &lt; B">Code</a></p>
<p><a href="/literal" title="Literal &amp;amp; symbol">Escaping</a></p>
<p><a href="/home">Home</a></p>"""
expected = [
    ["Guide", "/guide", "Field manual"],
    ["Map", "#map", 'The "Blue" trail'],
    ["Prices", "/price", "R&D | annual"],
    ["Code", "/code", "A < B"],
    ["Escaping", "/literal", "Literal &amp; symbol"],
    ["Home", "/home", None],
]


def links(md):
    return [
        [a.text_content(), a.get("href"), a.get("title")] for a in html.fromstring(render(md)).xpath("//a")
    ]


with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp, "guide.html")
    path.write_text(source)
    raw = subprocess.check_output([sys.argv[1], "markdown", path], timeout=10, text=True)
    out = {"spider": links(raw), "markdownify": links(markdownify(source))}
scores = {
    name: sum(a == b for a, b in zip(rows, expected)) if len(rows) == len(expected) else 0
    for name, rows in out.items()
}
print(
    json.dumps(
        dict(
            versions={n: version(n) for n in ["cmarkgfm", "markdownify", "lxml"]},
            expected=expected,
            **out,
            scores=scores,
            total=len(expected),
        )
    )
)
