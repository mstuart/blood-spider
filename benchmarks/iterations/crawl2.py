import json
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urldefrag, urljoin

from lxml import __version__, etree

cases = {
    "absolute": ("", '<entry><link href="https://shop.test/item"/></entry>', ["https://shop.test/item"]),
    "feed": (
        "https://shop.test/catalog/",
        '<entry><link href="item"/></entry>',
        ["https://shop.test/catalog/item"],
    ),
    "entry": (
        "https://shop.test/catalog/",
        '<entry xml:base="../sale/"><link href="one"/></entry><entry><link href="two"/></entry>',
        ["https://shop.test/sale/one", "https://shop.test/catalog/two"],
    ),
    "link": (
        "",
        '<entry><link xml:base="https://shop.test/p?id=1" href="?id=2"/></entry>',
        ["https://shop.test/p?id=2"],
    ),
    "nested": (
        "https://shop.test/en/",
        '<entry xml:base="docs/"><link xml:base="../de/" href="one#top"/><link href="../de/one"/></entry>',
        ["https://shop.test/en/de/one"],
    ),
}
results = {}
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "feed.xml"
    for name, (base, body, expected) in cases.items():
        attr = f' xml:base="{base}"' if base else ""
        doc = f'<feed xmlns="http://www.w3.org/2005/Atom"{attr}>{body}</feed>'
        path.write_text(doc)
        links = etree.fromstring(doc.encode()).findall("{*}entry/{*}link")
        ref = list(
            dict.fromkeys(urldefrag(urljoin(link.base or "", link.get("href"))).url for link in links)
        )
        run = subprocess.run(
            [sys.argv[1], "seeds", path, "--from", "feed"], capture_output=True, check=False, timeout=10
        )
        actual = json.loads(run.stdout) if run.returncode == 0 else {"exit": run.returncode}
        results[name] = {"expected": expected, "spider": actual, "lxml": ref}
scores = {
    impl: sum(row[impl] == row["expected"] for row in results.values()) for impl in ("spider", "lxml")
}
print(json.dumps({"scores": scores, "total": len(cases), "lxml_version": __version__, "cases": results}))
