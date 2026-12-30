#!/usr/bin/env python3
"""Run the catalog reader against a loopback-only Shopify fixture."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import subprocess
import sys
import threading
from urllib.parse import parse_qs, urlsplit


def product():
    return {
        "title": "Notebook", "vendor": "Paper", "handle": "notebook",
        "body_html": "<p>Blue &amp; <b>green</b></p><script>secret()</script>",
        "images": [{"src": "/never-fetch.jpg"}],
        "variants": [
            {"id": 101, "title": "Default Title", "price": "12.00",
             "available": True, "sku": None, "compare_at_price": "0.00"},
            {"id": 102, "title": "Large", "price": "14.90", "sku": "NB-L",
             "available": False, "compare_at_price": "19.00", "barcode": "0005"},
        ],
    }


class Store(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, body, status=200, redirect=None):
        kind = "text/plain" if isinstance(body, str) else "application/json"
        data = (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        if redirect:
            self.send_header("Location", redirect)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        mode = self.server.mode
        self.server.seen.append(self.path)
        if self.path == "/robots.txt":
            return self.send("User-agent: *\nDisallow: /private\nDisallow: /collections/blocked/\n")
        url = urlsplit(self.path)
        params = parse_qs(url.query)
        if set(params) != {"page", "limit"} or params["limit"] != ["250"]:
            return self.send("unexpected request", 400)
        page = int(params["page"][0])
        if url.path == "/collections.json":
            if mode == "empty":
                return self.send({"collections": []})
            if mode == "redirect":
                return self.send("", 302, "/private")
            if mode == "other_origin":
                return self.send("", 302, "http://127.0.0.1:1/elsewhere")
            if mode == "invalid":
                return self.send({"collections": [{"handle": "../private", "products_count": 1}]})
            if mode == "blocked":
                return self.send({"collections": [{"handle": "blocked", "products_count": 1}]})
            first = [{"handle": "summer-sale", "products_count": 10},
                     {"handle": "empty", "products_count": 0}]
            second = [{"handle": "featured", "products_count": 1}]
            return self.send({"collections": {1: first, 2: second}.get(page, [])})
        if url.path == "/collections/summer-sale/products.json":
            if mode == "repeat":
                return self.send({"products": [product()]})
            if page == 2 and mode == "bad":
                return self.send({"products": "malformed"})
            second = {"handle": "notepad", "title": "Notepad",
                      "variants": [{"id": 103, "price": "4.00", "available": True}]}
            return self.send({"products": {1: [product()], 2: [second]}.get(page, [])})
        if url.path == "/collections/featured/products.json":
            return self.send({"products": [product()] if page == 1 else []})
        return self.send("unexpected path", 400)


def main(executable):
    with ThreadingHTTPServer(("127.0.0.1", 0), Store) as site:
        worker = threading.Thread(target=site.serve_forever, daemon=True)
        worker.start()
        origin = f"http://127.0.0.1:{site.server_port}"

        def run(mode):
            site.mode = mode
            site.seen = []
            result = subprocess.run(
                [executable, "catalog", origin + "/ignored?query=ignored"],
                capture_output=True, text=True, timeout=20,
                env=dict(os.environ, NO_PROXY="*", no_proxy="*"),
            )
            assert site.seen[0] == "/robots.txt" and site.seen.count("/robots.txt") == 1, site.seen
            if mode == "empty":
                assert result.returncode == 1 and json.loads(result.stdout) == [], result
                return
            if mode != "success":
                assert result.returncode == 2 and not result.stdout, result
                return
            assert result.returncode == 0, result
            rows = json.loads(result.stdout)
            assert [r["identifier"] for r in rows] == [101, 102, 103], rows
            assert rows[0] == {
                "name": "Notebook", "price": "12.00", "brand": "Paper", "category": "Summer Sale",
                "identifier": 101, "sku": "", "stock": None, "image_url": "/never-fetch.jpg",
                "url": origin + "/collections/summer-sale/products/notebook",
                "description": "Blue & green", "old_price": "", "barcode": "",
            }, rows[0]
            assert rows[1]["stock"] == 0 and rows[1]["old_price"] == "19.00"
            assert rows[1]["name"] == "Notebook - Large" and rows[1]["barcode"] == "0005"
            assert rows[2]["image_url"] == "" and rows[2]["description"] == ""
            assert len(site.seen) == 9 and not any("empty" in url for url in site.seen), site.seen

        try:
            run("success")
            run("empty")
            for mode in ["blocked", "invalid", "redirect", "other_origin", "bad", "repeat"]:
                run(mode)
                assert len(site.seen) == (4 if mode in {"bad", "repeat"} else 2), site.seen
        finally:
            site.shutdown()
            worker.join()


if __name__ == "__main__":
    main(sys.argv[1])
