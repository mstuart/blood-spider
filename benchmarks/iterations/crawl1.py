import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scrapy import __version__
from scrapy.http import HtmlResponse
from scrapy.linkextractors import LinkExtractor

cases = [
    ("links", '<a href="/home">Home</a><a href="\n/docs/a\t">A</a><area href="&#9;/docs/b&#10;">'),
    ("base", '<base href="\n/docs/\t"><a href="one">One</a><a href="two">Two</a>'),
    ("cards", '<a data-url="\n/list one\n">Item</a>', "--follow", "a", "--follow-attr", "data-url"),
    ("next", '<a rel="next" href="\t?page=2\n">Next</a>', "--paginate"),
    ("plain", '<a href="/docs/x#test">x</a><a href="/docs/x">y</a>'),
]


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        data = html.encode() if self.path == "/start" else b""
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


with ThreadingHTTPServer(("127.0.0.1", 0), Site) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    url = origin + "/start"
    expected = {
        "links": ["/home", "/docs/a", "/docs/b"],
        "base": ["/docs/one", "/docs/two"],
        "cards": ["/list%20one"],
        "next": ["/start?page=2"],
        "plain": ["/docs/x"],
    }
    result = {}
    for name, html, *flags in cases:
        resp = HtmlResponse(url, body=html, encoding="utf-8")
        links = LinkExtractor(attrs=("data-url",) if name == "cards" else ("href",)).extract_links(resp)
        theirs = list(dict.fromkeys(l.url.partition("#")[0].removeprefix(origin) for l in links))
        proc = subprocess.run(
            [sys.argv[1], "crawl", url, "--depth", "1", "--delay-ms", "0", "--retries", "0", *flags],
            capture_output=True,
            env=dict(os.environ, no_proxy="*", NO_PROXY="*"),
            timeout=10,
            check=True,
        )
        ours = [row["url"].removeprefix(origin) for row in json.loads(proc.stdout)[1:]]
        result[name] = {"spider": ours, "scrapy": theirs}
    server.shutdown()
    scores = {
        impl: sum(row[impl] == expected[name] for name, row in result.items())
        for impl in ("spider", "scrapy")
    }
    print(
        json.dumps({"scores": scores, "total": len(cases), "scrapy_version": __version__, "cases": result})
    )
