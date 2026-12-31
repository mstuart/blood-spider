"""Compare post metadata on saved publisher pages with Parse.ly tags."""

import json
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

import trafilatura

pages = [
    ("East pier reopens", ["Ken Adams"], "2023-08-01T09:15:00Z", "https://example.org/news/pier"),
    (
        "Rail & ferry link approved",
        ["Sam Lin", "Rina Shah"],
        "2024-01-17T12:00:00Z",
        "https://example.org/news/rail",
    ),
]


def fields(title, author, date, url):
    return [title or "", author or "", (date or "")[:10], url or ""]


results = []
with tempfile.TemporaryDirectory() as tmp:
    file = Path(tmp) / "bulletin.html"
    for title, names, date, url in pages:
        authors = "".join(f'<meta name="parsely-author" content="{name}">' for name in names)
        html = f"""<html><head><title>Daily Bulletin</title>
        <meta name="parsely-type" content="post"><meta name="parsely-title" content="{escape(title)}">
        {authors}<meta name="parsely-pub-date" content="{date}">
        <meta name="parsely-link" content="{url}"></head>
        <body><article><p>Officials confirmed plans to restore the connection between the pier and the station.</p>
        <p>Passengers can use their existing tickets when they change services.</p></article></body></html>"""
        file.write_text(html)
        story = json.loads(subprocess.check_output([sys.argv[1], "article", file], timeout=10))
        meta = trafilatura.extract_metadata(html)
        results.append(
            {
                "expected": fields(title, "; ".join(names), date, url),
                "spider": fields(story["title"], story["author"], story["published"], story["canonical"]),
                "trafilatura": fields(meta.title, meta.author, meta.date, meta.url),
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
            "fields": ["title", "author", "published_day", "canonical"],
            "results": results,
            "scores": scores,
            "total": len(pages) * 4,
        }
    )
)
