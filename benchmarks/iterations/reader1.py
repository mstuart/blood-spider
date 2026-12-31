"""Compare journal metadata on local Highwire pages. Pass a Spider binary."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import trafilatura

pages = [
    ("Coastal monsoon trends", ["April Finch", "John Lucy"], "2023/08/10", "citation_publication_date"),
    ("Counting orchard bees", ["Rosa Diaz"], "2022-04-16", "citation_date"),
]


def fields(title, author, date):
    return [title or "", author or "", (date or "").replace("/", "-")]


results = []
with tempfile.TemporaryDirectory() as tmp:
    file = Path(tmp) / "journal.html"
    for title, names, date, key in pages:
        tags = "".join(f'<meta name="citation_author" content="{name}">' for name in names)
        html = f"""<html><head><title>Research archive</title>
        <meta name="citation_title" content="{title}">{tags}
        <meta name="{key}" content="{date}"></head><body><article>
        <p>We compared field observations from ten stations across three regions over five summers.</p>
        <p>Results varied with elevation and the timing of the first rainfall.</p></article></body></html>"""
        file.write_text(html)
        meta = trafilatura.extract_metadata(html)
        story = json.loads(subprocess.check_output([sys.argv[1], "article", file], timeout=10))
        results.append(
            {
                "expected": fields(title, "; ".join(names), date),
                "spider": fields(story["title"], story["author"], story["published"]),
                "trafilatura": fields(meta.title, meta.author, meta.date),
            }
        )
scores = {
    name: sum(a == b for row in results for a, b in zip(row[name], row["expected"]))
    for name in ["spider", "trafilatura"]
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
