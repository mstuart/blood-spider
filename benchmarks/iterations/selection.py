"""Compare repeated value extraction from UTF-8 pages with a fixed selector."""

import json
import subprocess
import sys
from statistics import median
from time import perf_counter_ns

import lxml
import scrapling
from lxml.cssselect import CSSSelector
from lxml.html import fromstring
from scrapling import Selector

pages = [
    f'<div class="result"><h2>Title {i}</h2><span>Nord</span><h2>Café &amp; tea</h2></div>'
    for i in range(1000 if "--many" in sys.argv else 100)
]
expected = [[f"Title {i}", "Café & tea"] for i in range(len(pages))]
payload = "".join(json.dumps(page, ensure_ascii=False) + "\n" for page in pages).encode()
css = "div.result h2"
xpath = "//div[@class='result']/h2"
compiled = CSSSelector(css)


def spider(mode, query):
    result = subprocess.run(
        [sys.argv[1], "batch", mode, query], input=payload, capture_output=True, check=False, timeout=10
    )
    if result.returncode == 2 and not result.stdout:
        return []
    result.check_returncode()
    return [json.loads(line)["values"] for line in result.stdout.splitlines()]


report = {
    "lxml": lxml.__version__,
    "scrapling": scrapling.__version__,
    "total": len(pages),
    "scores": {},
    "samples_ns": {},
}
for name, run in (
    ("scrapling", lambda: [Selector(page).css(css + "::text").getall() for page in pages]),
    ("lxml", lambda: [[n.text_content() for n in compiled(fromstring(page))] for page in pages]),
    ("spider", lambda: spider("css", css)),
    ("spider_xpath", lambda: spider("xpath", xpath)),
):
    rows = run()
    report["scores"][name] = sum(a == b for a, b in zip(rows, expected, strict=True)) if rows else 0
    if rows:
        samples = []
        for _ in range(9 if "--many" in sys.argv else 7):
            start = perf_counter_ns()
            current = run()
            samples.append(perf_counter_ns() - start)
            if current != rows:
                raise ValueError("inconsistent extraction")
        report["samples_ns"][name] = samples
        report[name + "_ms"] = median(samples) / 1e6
print(json.dumps(report))
