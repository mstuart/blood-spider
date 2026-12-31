"""Resolve identical markup against distinct page URLs, including host changes."""

import json
import subprocess
import sys
from statistics import median
from time import perf_counter_ns

import scrapy
from scrapy.http import HtmlResponse
from scrapy.linkextractors import LinkExtractor

pages = [
    {
        "url": f"https://host{i % 3}.invalid/news/{i}/entry",
        "html": '<a href="about">About</a><a href="../index#read">Index</a>',
    }
    for i in range(100)
]
expected = [
    [f"https://host{i % 3}.invalid/news/{i}/about", f"https://host{i % 3}.invalid/news/index"]
    for i in range(100)
]
payload = "".join(json.dumps(p) + "\n" for p in pages).encode()
extractor = LinkExtractor()


def reference():
    return [
        [
            link.url.partition("#")[0]
            for link in extractor.extract_links(HtmlResponse(p["url"], body=p["html"], encoding="utf-8"))
        ]
        for p in pages
    ]


def spider():
    run = subprocess.run(
        [sys.argv[1], "batch", "links"], input=payload, timeout=10, capture_output=True, check=False
    )
    if run.returncode == 2 and not run.stdout:
        return []
    run.check_returncode()
    return [json.loads(row)["links"] for row in run.stdout.splitlines()]


report = {"version": scrapy.__version__, "total": len(pages), "scores": {}, "samples_ns": {}}
for name, execute in (("scrapy", reference), ("spider", spider)):
    rows = execute()
    report["scores"][name] = sum(a == b for a, b in zip(rows, expected, strict=True)) if rows else 0
    if rows:
        samples = []
        for _ in range(7):
            start = perf_counter_ns()
            current = execute()
            samples.append(perf_counter_ns() - start)
            if current != rows:
                raise ValueError("inconsistent results")
        report["samples_ns"][name] = samples
        report[name + "_ms"] = median(samples) / 1e6
print(json.dumps(report))
