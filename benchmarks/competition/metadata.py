"""Run with Python, trafilatura==2.4.0, and the path to the Spider binary.

Fixed synthetic regression cases. Score exact field matches against explicit
labels on the same saved UTF-8 HTML. Each timed sample covers all cases.
Spider starts a process per page and also extracts the body. Trafilatura runs
extract_metadata in process. The timings are for repeat runs of each reader,
not a comparison of their speed.
"""
import argparse
from importlib.metadata import version
import json
from pathlib import Path
import sys

from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from trafilatura import extract_metadata


FIELDS = ("title", "author", "published", "canonical")
CASES = {
    "news": (
        {"@context": "https://schema.org", "@type": "NewsArticle",
         "headline": "Rail link opens on Monday", "datePublished": "2024-01-20",
         "author": {"@type": "Person", "name": "Alice West"},
         "url": "https://example.org/rail"},
        "",
        ("Rail link opens on Monday", "Alice West", "2024-01-20", "https://example.org/rail"),
    ),
    "blog_graph": (
        {"@context": "https://schema.org", "@graph": [
            {"@type": "Organization", "name": "County Weekly", "url": "https://example.org/"},
            {"@type": "BlogPosting", "headline": "Notes from the new station",
             "datePublished": "2024-02-10",
             "mainEntityOfPage": {"@type": "WebPage", "@id": "https://example.org/blog"},
             "author": {"@type": "Person", "name": "María Sol"}}]},
        "",
        ("Notes from the new station", "María Sol", "2024-02-10", "https://example.org/blog"),
    ),
    "coauthors": (
        [{"@context": "https://schema.org", "@type": "Article",
          "headline": "Riding the line", "datePublished": "2024-03-23",
          "author": [{"@type": "Person", "name": "Marie Lee"},
                     {"@type": "Person", "name": "Adam Reed"}]}],
        '<link rel="canonical" href="https://example.org/ride">',
        ("Riding the line", "Marie Lee; Adam Reed", "2024-03-23", "https://example.org/ride"),
    ),
    "html_metadata": (
        {"@context": "https://schema.org", "@type": "WebSite", "name": "The Journal",
         "url": "https://example.org/"},
        '<meta property="og:title" content="A year on the rails">'
        '<meta name="author" content="Mia Page">'
        '<meta property="article:published_time" content="2025-01-20">'
        '<link rel="canonical" href="https://example.org/year">',
        ("A year on the rails", "Mia Page", "2025-01-20", "https://example.org/year"),
    ),
}


def page(data, head):
    return (f'<html><head>{head}<script type="application/ld+json">'
            f'{json.dumps(data, ensure_ascii=False)}</script></head><body>'
            '<article><p>Passengers can board the first train at the northern '
            'end of the platform. Tickets are available at the station.</p>'
            '</article></body></html>')


def measure(read, grouped=False):
    samples = []
    first = None
    for _ in range(5):
        start = perf_counter_ns()
        records = read() if grouped else {name: read(name) for name in CASES}
        samples.append(perf_counter_ns() - start)
        if first is not None and first != records:
            raise ValueError("metadata changed between runs")
        first = records
    correct = sum(a == b for name, values in first.items()
                  for a, b in zip(values, CASES[name][2], strict=True))
    return dict(correct=correct, actual=first, samples_ns=samples,
                median_ms=median(samples) / 1_000_000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spider", type=Path)
    binary = parser.parse_args().spider.resolve()
    pages = {name: page(data, head) for name, (data, head, _) in CASES.items()}
    with TemporaryDirectory() as tmp:
        paths = {name: Path(tmp) / f"{name}.html" for name in CASES}
        for name, path in paths.items():
            path.write_text(pages[name], encoding="utf-8")

        def spider(name):
            result = subprocess.check_output([binary, "article", paths[name]], timeout=15)
            row = json.loads(result)
            return tuple(row[field] for field in FIELDS)

        def trafilatura(name):
            row = extract_metadata(pages[name])
            return tuple(v or "" for v in (row.title, row.author, row.date, row.url))

        result = dict(fields=FIELDS, total=len(CASES) * len(FIELDS),
                      expected={k: case[2] for k, case in CASES.items()},
                      spider=measure(spider), trafilatura=measure(trafilatura),
                      trafilatura_version=version("trafilatura"))
        if batch.available(binary):
            def grouped():
                rows = batch.run(binary, "article", pages)
                return {k: tuple(v[f] for f in FIELDS) for k, v in rows.items()}
            result["spider_batch"] = measure(grouped, True)
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import batch
    main()
