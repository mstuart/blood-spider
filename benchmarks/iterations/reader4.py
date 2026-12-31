"""Score title, creators and issue date on local Dublin Core archive pages."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import trafilatura

pages = [
    ("DC", "Survey of river habitats", ["Lara Young", "Mark Shah"], "Date.Issued", "2021-09-25"),
    ("DCTERMS", "Canal restoration plans", ["Isabel King"], "issued", "2022-04-16"),
    ("DCTERMS", "Walking the towpath", ["Lucy Field"], "modified", "2024-02-02"),
]
results = []
with tempfile.TemporaryDirectory() as tmp:
    file = Path(tmp) / "archive.html"
    for prefix, title, names, key, date in pages:
        creators = "".join(f'<meta name="{prefix}.creator" content="{name}">' for name in names)
        html = f"""<html><head><title>Waterways archive</title>
        <meta name="{prefix}.title" content="{title}">{creators}
        <meta name="{prefix}.{key}" content="{date}"></head>
        <body><article><p>The river valley supports a wide range of wildlife along its winding banks.</p>
        <p>Survey teams documented the plants and animals that share this habitat.</p></article></body></html>"""
        file.write_text(html)
        story = json.loads(subprocess.check_output([sys.argv[1], "article", file], timeout=10))
        meta = trafilatura.extract_metadata(html)
        results.append(
            {
                "case": prefix + "." + key,
                "expected": [title, "; ".join(names), date if key != "modified" else ""],
                "spider": [story["title"], story["author"], story["published"]],
                "trafilatura": [meta.title or "", meta.author or "", meta.date or ""],
            }
        )
scores = {
    name: sum(a == b for row in results for a, b in zip(row["expected"], row[name]))
    for name in ("spider", "trafilatura")
}
print(
    json.dumps(
        {
            "version": trafilatura.__version__,
            "fields": ["title", "author", "published"],
            "results": results,
            "scores": scores,
            "total": len(pages) * 3,
        }
    )
)
