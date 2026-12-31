"""Check status placeholders and inline examples after GFM rendering."""

import json
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

from cmarkgfm import github_flavored_markdown_to_html as render
from markdownify import markdownify

cases = [
    ("<p>---</p>", "<p>---</p>"),
    ("<p>-</p>", "<p>-</p>"),
    ("<p>+</p>", "<p>+</p>"),
    ("<p>Out of stock<br>---</p>", "<p>Out of stock<br />\n---</p>"),
    ("<p>Pending<br>===</p>", "<p>Pending<br />\n===</p>"),
    ("<p>-20%</p>", "<p>-20%</p>"),
    ("<hr>", "<hr />"),
    ("<p>Type <code> a </code> exactly</p>", "<p>Type <code> a </code> exactly</p>"),
    ("<p>Copy <code>  x  </code>.</p>", "<p>Copy <code>  x  </code>.</p>"),
    ("<p><code>line\n\nbreak</code></p>", "<p><code>line  break</code></p>"),
    ("<p><code> </code></p>", "<p><code> </code></p>"),
]
results = []
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp, "page.html")
    for source, expected in cases:
        path.write_text(source)
        raw = subprocess.check_output([sys.argv[1], "markdown", path], timeout=10, text=True)
        results.append(
            {
                "source": source,
                "expected": expected,
                "spider": render(raw).strip(),
                "markdownify": render(markdownify(source)).strip(),
            }
        )
scores = {name: sum(r[name] == r["expected"] for r in results) for name in ["spider", "markdownify"]}
print(
    json.dumps(
        {
            "versions": {n: version(n) for n in ["cmarkgfm", "markdownify"]},
            "results": results,
            "scores": scores,
            "total": len(results),
        }
    )
)
