#!/usr/bin/env python3
"""Check local query plans. Run python3 scripts/query.py ./spider."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main(executable):
    with tempfile.TemporaryDirectory() as folder:
        html = Path(folder) / "page.html"
        plan = Path(folder) / "plan.json"
        html.write_text(
            '<main><aside>Advertisement</aside>'
            '<p><a href="/one">Blue 12</a></p>'
            '<p><a href="/two">Green 23</a></p></main>',
            encoding="utf-8",
        )

        def run(spec, expected):
            plan.write_text(json.dumps(spec), encoding="utf-8")
            proc = subprocess.run(
                [executable, "query", str(html), "--query", str(plan)],
                text=True, capture_output=True, timeout=10,
            )
            if expected is None:
                assert proc.returncode == 2 and not proc.stdout, proc
                return
            assert proc.returncode == 0, proc
            assert json.loads(proc.stdout) == dict(count=len(expected), values=expected), proc

        run({"steps": [{"css": "main"}, {"css": "a::attr(href)"}]}, ["/one", "/two"])
        run({"steps": [{"text": "Blue", "partial": True}, {"axis": "parent"},
                       {"axis": "next"}, {"css": "a::text"}]}, ["Green 23"])
        run({"steps": [{"regex": "^blue", "ignore_case": True}, {"similar": 20}]}, ["Green 23"])
        run({"steps": [{"xpath": "//p[last()]/a[contains(@href,'tw')]/@href"}]}, ["/two"])
        run({"steps": [{"css": "main"}], "get": "links", "base": "https://example.org/"},
            ["https://example.org/one", "https://example.org/two"])
        run({"steps": [], "remove": "aside", "get": "clean"}, ["Blue 12 Green 23"])
        run({"steps": [{"css": "a"}], "matches": "[0-9]+"}, ["12", "23"])
        run({"steps": [{"css": "a"}, {"axis": "bogus"}]}, None)
        run({"steps": [{"css": "a::text"}], "get": "html"}, None)
        run({"steps": [{"css": "missing"}, {"regex": "["}]}, None)
        html.write_text(
            '<h1>Catalog</h1><p><strong>Price</strong> <a href="/one">12</a></p>'
            '<script>hidden()</script><a href="javascript:void(0)">More</a>',
            encoding="utf-8",
        )
        proc = subprocess.run(
            [executable, "markdown", str(html)],
            text=True, capture_output=True, timeout=10, check=True,
        )
        assert proc.stdout == "# Catalog\n\n**Price** [12](/one)\n\nMore\n", proc


if __name__ == "__main__":
    main(sys.argv[1])
