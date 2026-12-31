"""Compare offline extraction of same-origin links with Scrapy, including CLI overhead."""

import json
import subprocess
import sys
from statistics import median
from time import perf_counter_ns

import scrapy
from scrapy.http import HtmlResponse
from scrapy.linkextractors import LinkExtractor

base = "https://samples.invalid/index"
pages = [
    f'<base href="/s/{i}/"><a href="a">A</a><area href="b">'
    '<a href="a#two">Other A</a><a href="../c?d=1&amp;e=2">C</a>'
    for i in range(100)
]
expected = [
    [
        f"https://samples.invalid/s/{i}/a",
        f"https://samples.invalid/s/{i}/b",
        "https://samples.invalid/s/c?d=1&e=2",
    ]
    for i in range(len(pages))
]
payload = "".join(json.dumps(page) + "\n" for page in pages).encode()
extractor = LinkExtractor()


def reference():
    result = []
    for page in pages:
        response = HtmlResponse(base, body=page, encoding="utf-8")
        result.append(
            list(dict.fromkeys(link.url.partition("#")[0] for link in extractor.extract_links(response)))
        )
    return result


def spider():
    result = subprocess.run(
        [sys.argv[1], "batch", "links", base], input=payload, capture_output=True, check=False, timeout=10
    )
    if result.returncode == 2 and not result.stdout:
        return []
    result.check_returncode()
    return [json.loads(line)["links"] for line in result.stdout.splitlines()]


report = {"version": scrapy.__version__, "total": len(pages), "scores": {}, "samples_ns": {}}
for name, run in (("scrapy", reference), ("spider", spider)):
    rows = run()
    report["scores"][name] = sum(a == b for a, b in zip(rows, expected, strict=True)) if rows else 0
    if rows:
        samples = []
        for _ in range(7):
            start = perf_counter_ns()
            current = run()
            samples.append(perf_counter_ns() - start)
            if current != rows:
                raise ValueError("inconsistent extraction")
        report["samples_ns"][name] = samples
        report[name + "_ms"] = median(samples) / 1e6
print(json.dumps(report))
