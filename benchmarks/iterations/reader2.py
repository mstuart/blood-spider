"""Compare JSON-LD bylines on saved news, blog and feature pages."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import trafilatura


def person(first, last):
    return {"@type": "Person", "givenName": first, "familyName": last}


cases = [
    ("NewsArticle", "Footbridge restored after floods", person("Elisa", "Crow"), "Elisa Crow"),
    (
        "BlogPosting",
        "Public access to coastal paths",
        [person("Mira", "Chen"), person("Fiona", "Marsh")],
        "Mira Chen; Fiona Marsh",
    ),
    (
        "Article",
        "Tracking seals from the shore",
        [{"@type": "Person", "name": "Otis Scott"}, person("Nara", "Singh")],
        "Otis Scott; Nara Singh",
    ),
]
results = []
with tempfile.TemporaryDirectory() as tmp:
    file = Path(tmp) / "report.html"
    for kind, headline, author, expected in cases:
        data = {"@context": "https://schema.org", "@type": kind, "headline": headline, "author": author}
        html = f"""<html><head><title>{headline}</title>
        <script type="application/ld+json">{json.dumps(data)}</script></head>
        <body><article><h1>{headline}</h1>
        <p>Volunteers worked with local landowners to open a new route towards the sea.</p>
        <p>They will lead guided walks along the coast every Saturday from April.</p></article></body></html>"""
        file.write_text(html)
        story = json.loads(subprocess.check_output([sys.argv[1], "article", file], timeout=10))
        meta = trafilatura.extract_metadata(html)
        results.append(
            {
                "kind": kind,
                "expected": expected,
                "spider": story["author"],
                "trafilatura": meta.author or "",
            }
        )
scores = {name: sum(row[name] == row["expected"] for row in results) for name in ("spider", "trafilatura")}
print(
    json.dumps(
        {
            "version": trafilatura.__version__,
            "fields": ["author"],
            "results": results,
            "scores": scores,
            "total": len(cases),
        }
    )
)
