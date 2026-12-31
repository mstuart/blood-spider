"""Compare offline sitemap imports with Scrapy 2.20.0. Run with a Spider binary path.

Use independent ordered URL lists as the oracle. De-duplicate Scrapy's emitted
requests by URL to match the seed import contract. No requests are sent.
"""
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import scrapy
from scrapy.http import XmlResponse
from scrapy.spiders import SitemapSpider


BASE = "https://example.org/"
NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
XHTML = "http://www.w3.org/1999/xhtml"


def corpus():
    def urlset(rows):
        return f'<urlset xmlns="{NS}" xmlns:xhtml="{XHTML}">{rows}</urlset>'

    def localized(page):
        return (
            f"<url><loc>{BASE}{page}</loc>"
            f'<xhtml:link rel="alternate" hreflang="en" href="{BASE}{page}"/>'
            f'<xhtml:link rel="alternate" hreflang="de" href="{BASE}de/{page}"/>'
            f'<xhtml:link rel="alternate" hreflang="fr" href="{BASE}fr/{page}"/></url>'
        )

    single = urlset(localized("about"))
    yield "default", single, False, [BASE + "about"]
    yield "self_and_two_locales", single, True, [BASE + p for p in ("about", "de/about", "fr/about")]
    prefixed = (
        f'<s:urlset xmlns:s="{NS}" xmlns:h="{XHTML}"><s:url><s:loc>{BASE}es</s:loc>'
        f'<h:link rel="alternate" hreflang="x-default" href="{BASE}choose?a=1&amp;b=2"/>'
        "</s:url></s:urlset>"
    )
    yield "prefix_and_query", prefixed, True, [BASE + "es", BASE + "choose?a=1&b=2"]
    reciprocal = urlset(
        f'<url><loc>{BASE}en</loc><xhtml:link rel="alternate" hreflang="de" href="{BASE}de"/></url>'
        f'<url><loc>{BASE}de</loc><xhtml:link rel="alternate" hreflang="en" href="{BASE}en"/></url>'
    )
    yield "reciprocal", reciprocal, True, [BASE + "en", BASE + "de"]
    index = f'<sitemapindex xmlns="{NS}"><sitemap><loc>{BASE}1.xml</loc></sitemap></sitemapindex>'
    yield "index", index, False, [BASE + "1.xml"]
    batch = urlset("".join(localized(i) for i in range(200)))
    yield "batch_default", batch, False, [f"{BASE}{i}" for i in range(200)]
    yield "batch_alternates", batch, True, [
        f"{BASE}{prefix}{i}" for i in range(200) for prefix in ("", "de/", "fr/")
    ]


def spider_import(exe, path, alternates):
    cmd = [exe, "seeds", path, "--from", "sitemap"]
    if alternates:
        cmd.append("--alternates")
    result = subprocess.run(cmd, capture_output=True, timeout=30)
    if result.returncode == 2 and alternates and b"Usage.Option" in result.stderr:
        return None  # Older Spider binaries reject the flag.
    result.check_returncode()
    return json.loads(result.stdout)


def scrapy_import(body, alternates):
    spider = SitemapSpider(name="offline", sitemap_alternate_links=alternates)
    response = XmlResponse(BASE + "sitemap.xml", body=body)
    return list(dict.fromkeys(req.url for req in spider._parse_sitemap(response)))


def measure(run, expected):
    samples = []
    for _ in range(5):
        start = perf_counter_ns()
        actual = run()
        samples.append((perf_counter_ns() - start) / 1_000_000)
        if actual != expected:
            raise ValueError("inconsistent timing fixture result")
    return {"samples_ms": samples, "median_ms": median(samples)}


def benchmark(exe, path):
    report = {
        "task": "sitemap",
        "cases": 0,
        "scrapy_version": scrapy.__version__,
        "method": (
            "Exact ordered URLs per fixture, deduplicating Scrapy requests by URL. "
            "Five samples after one correctness run per batch. 200 rows, 200 default "
            "or 600 unique alternate-inclusive URLs. Spider includes process startup, "
            "local file I/O and JSON decoding. Scrapy runs in-process from bytes, "
            "including spider, response and request construction. No network. "
            "These timings measure different interfaces."
        ),
        "spider": {"correct": 0, "mismatches": []},
        "scrapy": {"correct": 0, "mismatches": []},
    }
    for name, xml, alternates, expected in corpus():
        body = xml.encode()
        path.write_bytes(body)
        report["cases"] += 1
        for key, run in (
            ("spider", lambda: spider_import(exe, path, alternates)),
            ("scrapy", lambda: scrapy_import(body, alternates)),
        ):
            result = report[key]
            if run() != expected:
                result["mismatches"].append(name)
                continue
            result["correct"] += 1
            if name == "batch_default":
                result.update(measure(run, expected))
            if name == "batch_alternates":
                result["alternates"] = measure(run, expected)
    return report


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        print(json.dumps(benchmark(Path(sys.argv[1]).resolve(strict=True), Path(folder) / "map.xml")))
