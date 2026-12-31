"""Compare paragraph vs ordered-list semantics after GFM rendering."""

import json
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

from cmarkgfm import github_flavored_markdown_to_html as render
from markdownify import markdownify

cases = [
    ("<p>2025. Field notes</p>", "<p>2025. Field notes</p>"),
    ("<p>2) North entrance</p>", "<p>2) North entrance</p>"),
    ("<p>1.<em> Revised</em></p>", "<p>1. <em>Revised</em></p>"),
    ("<p><span>12</span>. Platform</p>", "<p>12. Platform</p>"),
    ("<p>Address<br>1. Market Street</p>", "<p>Address<br />\n1. Market Street</p>"),
    ("<p>12.99 USD</p>", "<p>12.99 USD</p>"),
    ("<ol><li>East</li><li>West</li></ol>", "<ol>\n<li>East</li>\n<li>West</li>\n</ol>"),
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
