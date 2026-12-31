"""Compare native XPath filters with lxml on a local inventory."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from lxml import __version__, html

source = """<main>
<article id="A" data-stock="ready">Blue <b>linen</b> shirt</article>
<article id="B" hidden data-stock="sold">Red</article>
<article id="C">Blue </article>
<article id="D" data-stock="ready"><strong>Clearance</strong></article>
</main>"""
cases = [
    ("not(@hidden)", ["A", "C", "D"]),
    ("@data-stock != 'sold'", ["A", "D"]),
    ("not(@data-stock='sold')", ["A", "C", "D"]),
    ("not(contains(@data-stock,'ead'))", ["B", "C"]),
    ("text()!='Blue '", ["A", "B"]),
    ("not(text()='Blue ')", ["B", "D"]),
    ("not(text())", ["D"]),
    ("@data-stock='ready'", ["A", "D"]),
]
results = []
tree = html.fromstring(source)
with tempfile.TemporaryDirectory() as tmp:
    page, plan = Path(tmp, "stock.html"), Path(tmp, "plan.json")
    page.write_text(source)
    for predicate, expected in cases:
        path = f"//article[{predicate}]/@id"
        plan.write_text(json.dumps({"steps": [{"xpath": path}]}))
        p = subprocess.run(
            [sys.argv[1], "query", page, "--query", plan],
            timeout=10,
            capture_output=True,
            check=False,
            text=True,
        )
        assert p.returncode in (0, 2), p
        spider = json.loads(p.stdout)["values"] if not p.returncode else p.stderr.strip()
        results.append({"path": path, "expected": expected, "spider": spider, "lxml": tree.xpath(path)})
scores = {n: sum(r[n] == r["expected"] for r in results) for n in ("spider", "lxml")}
print(json.dumps({"version": __version__, "results": results, "scores": scores, "total": len(results)}))
