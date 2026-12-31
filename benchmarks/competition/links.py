"""Compare crawl destinations to Scrapy's LinkExtractor on local custom attributes."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from threading import Thread
from time import perf_counter_ns
from urllib.parse import urlsplit

from scrapy.http import HtmlResponse
from scrapy.linkextractors import LinkExtractor

HTML = b'''<html><head><base href="/stock/"></head><body>
<a class="product" href="/fallthrough" data-url="one">First</a>
<a class="product" data-url="one#more">Same product</a>
<a class="product" data-url="/sale/two">Second</a>
<a class="product" data-url="three?q=1&amp;lang=fr">Third</a>
<a class="product" data-url="four">Fourth</a>
<a class="product" href="/ordinary">Missing attribute</a>
<a data-url="unrelated">Wrong class</a></body></html>'''
EXPECTED = ["/stock/one", "/sale/two", "/stock/three?q=1&lang=fr", "/stock/four"]


class Site(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.log.append(self.path)
        body = {"/robots.txt": b"User-agent: *\nAllow: /\n", "/": HTML}.get(self.path, b"<p>Item</p>")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def scrapy_links(origin):
    response = HtmlResponse(origin + "/", body=HTML, encoding="utf-8")
    links = LinkExtractor(attrs=("data-url",), restrict_css="a.product", canonicalize=False)
    paths = []
    for link in links.extract_links(response):
        parsed = urlsplit(link.url)
        url = parsed.path + ("?" + parsed.query if parsed.query else "")
        if url not in paths:
            paths.append(url)
    return paths


def measure(exe, site):
    origin = f"http://127.0.0.1:{site.server_port}"
    supported = b"--follow-attr" in subprocess.check_output([exe, "--help"], timeout=10)
    args = [exe, "crawl", origin + "/", "--jobs", "1", "--delay-ms", "0",
            "--retries", "0", "--depth", "1", "--follow", "a.product"]
    if supported:
        args += ["--follow-attr", "data-url"]

    def crawl():
        site.log.clear()
        pages = json.loads(subprocess.check_output(args, timeout=10, env=dict(os.environ,
                               NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")))
        paths = [p["url"].removeprefix(origin) for p in pages[1:]]
        if site.log != ["/robots.txt", "/", *paths]:
            raise ValueError("Unexpected HTTP traffic")
        return paths

    result = dict(expected=EXPECTED, custom_attribute=supported)
    for name, run in (("scrapy", lambda: scrapy_links(origin)), ("spider", crawl)):
        paths = run()
        if name == "scrapy" and paths != EXPECTED:
            raise ValueError(paths)
        samples = []
        for _ in range(7):
            start = perf_counter_ns()
            observed = run()
            samples.append(perf_counter_ns() - start)
            if observed != paths:
                raise ValueError("inconsistent destinations")
        result[name] = dict(paths=paths, correct=sum(a == b for a, b in zip(EXPECTED, paths)),
                            samples_ns=samples, median_ms=round(median(samples) / 1e6, 4))
    return result


if __name__ == "__main__":
    with HTTPServer(("127.0.0.1", 0), Site) as site:
        site.log = []
        thread = Thread(target=site.serve_forever, args=(0.025,), daemon=True)
        thread.start()
        try:
            print(json.dumps(measure(Path(sys.argv[1]).resolve(strict=True), site)))
        finally:
            site.shutdown()
            thread.join()
