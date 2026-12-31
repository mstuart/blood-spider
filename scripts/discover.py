#!/usr/bin/env python3
"""Check automatic extraction on saved HTML and an isolated loopback site."""
import json
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def main(executable):
    def run(*args, status=0):
        proc = subprocess.run([executable, *args], text=True, capture_output=True, timeout=15)
        assert proc.returncode == status, (args, proc.returncode, proc.stderr, proc.stdout[:400])
        if status == 2 or "--output" in args:
            assert not proc.stdout, proc
            return
        if "--stream" in args or "jsonl" in args:
            return [json.loads(line) for line in proc.stdout.splitlines()]
        return json.loads(proc.stdout)

    cards = EXAMPLES / "discover.html"
    report = run("discover", cards)
    assert report["issues"] == []
    first, second = report["items"]
    assert [(i["name"], i["price"], i["sku"], i["url"]) for i in (first, second)] == [
        ("Field Notes", "29.00", "FN-18", "/notes"), ("Pocket Map", "$12.50", "PM-12", "/map")]
    assert first["image"] == "/notes.png" and first["currency"] == "USD"
    assert second["image"] == second["currency"] == ""
    for item in (first, second):
        assert item["kind"] == "Product" and item["source"] == "repeated"
        for e in item["evidence"]:
            assert item[e["field"]] and e["location"].startswith(item["location"])
    assert first["location"] != second["location"]
    evidence = next(e for e in first["evidence"] if e["field"] == "price")
    assert evidence["via"] == "itemprop: price"
    price, = run("extract", cards, "--xpath", evidence["location"] + "/@content")
    assert price["data"]["value"] == first["price"]
    assert [(p["rel"], p["url"], p["source"]) for p in report["pagination"]] == [("next", "?page=2", "rel")]
    table = run("discover", EXAMPLES / "discover-table.html")
    assert [(i["source"], i["name"]) for i in table["items"]] == [
        ("jsonld", "South Pier book fair"), ("table", "Winter Birds"), ("table", "Sea Views")]
    assert table["items"][1]["price"] == "6.00"
    assert [cell["label"] for cell in table["items"][1]["columns"]] == ["sku", "title", "price", "currency"]
    for name in ("original", "changed", "moved", "jsonld"):
        item, = run("discover", EXAMPLES / f"{name}.html")["items"]
        assert item["name"] == "Field Notes" and item["price"] == "29.00"
    for flags in [("--type", "Product"), ("--text",), ("--format", "jsonl"), ("--discover",)]:
        run("discover", cards, *flags, status=2)

    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "page.html"
        output = Path(tmp) / "result.json"
        file.write_text("<nav>Menu</nav>", encoding="utf-8")
        assert run("discover", file, status=1) == dict(items=[], pagination=[], issues=[])
        run("discover", file, "--output", file, status=2)
        assert file.read_text() == "<nav>Menu</nav>"
        run("discover", cards, "--output", output)
        assert json.loads(output.read_text()) == report
        file.write_text("""<!doctype html>
            <script type="application/ld+json">
            {"@context":"https://schema.org","@type":"Product","name":"Saffron",
             "offers":{"@type":"Offer","priceSpecification":[
               {"@type":"UnitPriceSpecification","priceType":"https://schema.org/StrikethroughPrice","price":"9.95","priceCurrency":"USD"},
               {"@type":"UnitPriceSpecification","price":"5.25","priceCurrency":"USD"}]}}
            </script>
            <div itemscope itemtype="https://schema.org/Product">
              <span itemprop="name">Paprika</span>
              <div itemscope itemprop="offers" itemtype="https://schema.org/Offer"><meta itemprop="price" content="8.50"></div>
              <div itemscope itemprop="offers" itemtype="https://schema.org/Offer"><meta itemprop="priceCurrency" content="EUR"></div>
            </div>""", encoding="utf-8")
        saffron, paprika = run("discover", file)["items"]
        assert (saffron["name"], saffron["price"], saffron["currency"]) == ("Saffron", "5.25", "USD")
        assert (paprika["name"], paprika["price"], paprika["currency"]) == ("Paprika", "", "")
        assert {e["field"] for e in paprika["evidence"] if e["via"] == "ambiguous"} == {"price", "currency"}
        for payload in (b"\xff", b"x" * 2097153, b"<div>" * 129, b"<article data-name='x' data-price='1'></article>" * 10001):
            file.write_bytes(payload)
            run("discover", file, "--output", output, status=2)
            assert json.loads(output.read_text()) == report

    visits = []
    pages = {
        "/robots.txt": "User-agent: *\nAllow: /\n",
        "/": '<a class="visit" href="/shop">Shop</a><a href="/other">Other</a>',
        "/shop": cards.read_text(encoding="utf-8"),
        "/review": cards.read_text(encoding="utf-8").replace(
            "</head>", '<script type="application/ld+json" src="/external"></script></head>'),
    }

    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            visits.append(self.path)
            body = pages.get(self.path, "").encode()
            self.send_response(200 if body else 404)
            self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        origin = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            assert run("discover", origin + "/shop", "--timeout-ms", "3000") == report
            assert visits == ["/robots.txt", "/shop"], visits
            visits.clear()
            review = run("discover", origin + "/review", status=1)
            assert review == dict(report, issues=[dict(script=1, reason="external")])
            assert visits == ["/robots.txt", "/review"], visits
            for flags in [("--articles",), ("--css", "article"), ("--format", "csv")]:
                run("crawl", origin, "--discover", *flags, status=2)
            for flags in [(), ("--format", "jsonl"), ("--stream",)]:
                visits.clear()
                rows = run("crawl", origin + "/", "--discover", "--depth", "1", "--delay-ms", "0",
                           "--follow", "a.visit", *flags)
                assert rows == [
                    dict(source=origin + "/", discovery=dict(items=[], issues=[], pagination=[])),
                    dict(source=origin + "/shop", discovery=report)]
                assert visits == ["/robots.txt", "/", "/shop"], visits
            rows = run("crawl", origin + "/review", "--discover", "--depth", "0", status=1)
            assert rows == [dict(source=origin + "/review", discovery=review)]
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main(sys.argv[1])
    print("Discovery checks passed for saved HTML, live HTML, buffered exports and streams")
