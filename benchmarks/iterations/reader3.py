"""Compare publisher metadata on local specialized Schema.org article pages."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import trafilatura

pages = [
    ("ScholarlyArticle", "Long term changes in coastal rainfall", "Amelia Scott", "2022-04-07"),
    ("TechArticle", "Calibrating a rain gauge", "Ravi Patel", "2023-07-15"),
    ("AnalysisNewsArticle", "Why the annual rainfall report matters", "Lena Wells", "2024-01-11"),
    ("LiveBlogPosting", "Storm updates along the coast", "Sara King", "2023-03-15"),
]
results = []
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "feature.html"
    for kind, title, author, date in pages:
        data = {
            "@context": "https://schema.org",
            "@type": kind,
            "headline": title,
            "author": {"@type": "Person", "name": author},
            "datePublished": date,
        }
        html = f"""<html><head><title>Weather Bureau</title>
        <script type="application/ld+json">{json.dumps(data)}</script></head>
        <body><article><p>Local stations collect rainfall measurements across the entire county.</p>
        <p>Observers check the instruments every Friday and submit each file for review.</p></article></body></html>"""
        path.write_text(html)
        story = json.loads(subprocess.check_output([sys.argv[1], "article", path], timeout=10))
        meta = trafilatura.extract_metadata(html)
        results.append(
            {
                "kind": kind,
                "expected": [title, author, date],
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
