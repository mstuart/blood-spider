import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scrapy import __version__
from scrapy.robotstxt import ProtegoRobotParser

cases = {
    "star": ("/literal%2A", ["/literal*", "/literalXYZ"], ["/literalXYZ"]),
    "dollar": ("/price%24", ["/price$", "/price"], ["/price"]),
    "query": ("/list?x=%2a$", ["/list?x=*", "/list?x=**"], ["/list?x=**"]),
    "wildcard": ("/ad/*/cost%24", ["/ad/3/cost$", "/ad/3/cost"], ["/ad/3/cost"]),
    "encoded": ("/literal%2A", ["/literal%2A", "/literal"], ["/literal"]),
}


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path not in ("/robots.txt", "/"):
            visits.append(self.path)
        data = robots if self.path == "/robots.txt" else html if self.path == "/" else b"OK"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


with ThreadingHTTPServer(("127.0.0.1", 0), Site) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    result = {}
    for name, (pattern, targets, expected) in cases.items():
        robots = f"User-agent: *\nDisallow: {pattern}\n".encode()
        html = "".join(f'<a href="{t}">go</a>' for t in targets).encode()
        parser = ProtegoRobotParser.from_crawler(None, robots)
        ref = [t for t in targets if parser.allowed(origin + t, "BloodSpider")]
        visits = []
        subprocess.run(
            [
                sys.argv[1],
                "crawl",
                origin + "/",
                "--depth",
                "1",
                "--jobs",
                "1",
                "--delay-ms",
                "0",
                "--retries",
                "0",
            ],
            capture_output=True,
            env=dict(os.environ, no_proxy="*", NO_PROXY="*"),
            timeout=10,
            check=True,
        )
        result[name] = {"spider": visits, "scrapy": ref, "expected": expected}
    server.shutdown()
    scores = {
        impl: sum(row[impl] == row["expected"] for row in result.values()) for impl in ("spider", "scrapy")
    }
    print(
        json.dumps({"scores": scores, "total": len(cases), "scrapy_version": __version__, "cases": result})
    )
