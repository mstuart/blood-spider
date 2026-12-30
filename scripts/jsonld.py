#!/usr/bin/env python3
"""Run with python3 scripts/jsonld.py ./spider. Only loopback is used."""
import http.server
import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path


def main(executable):
    def run(source, *args, code=0):
        proc = subprocess.run(
            [executable, "jsonld", source, *args],
            text=True, capture_output=True, timeout=15,
        )
        assert proc.returncode == code, proc
        if code == 2 or "--output" in args:
            assert not proc.stdout, proc
            return
        return json.loads(proc.stdout)

    example = Path(__file__).resolve().parents[1] / "examples" / "jsonld.html"
    product = run(example, "--type", "Product")
    assert product["scripts"] == 1 and product["issues"] == []
    assert len(product["items"]) == 1
    item = product["items"][0]
    assert item["script"] == 1 and item["pointer"] == "/@graph/1"
    assert item["value"]["sku"] == "FN-18"
    assert item["value"]["offers"]["price"] == "29.00"
    assert run(example, "--type", "Offer")["items"][0]["value"] == item["value"]["offers"]
    assert run(example, "--type", "NewsArticle", code=1) == dict(scripts=1, items=[], issues=[])
    for args in [("--type", ""), ("--type", " "), ("--type", "X", "--type", "Y"),
                 ("--format", "jsonl"), ("--css", "script")]:
        run(example, *args, code=2)

    with tempfile.TemporaryDirectory() as folder:
        html = Path(folder) / "page.html"
        output = Path(folder) / "report.json"
        html.write_text("<p>Nothing embedded</p>", encoding="utf-8")
        assert run(html, code=1) == dict(scripts=0, items=[], issues=[])
        html.write_text('<script type="application/ld+json">{"secret":broken}</script>'
                        + example.read_text(encoding="utf-8"), encoding="utf-8")
        run(html, "--output", html, code=2)
        run(html, "--type", "Product", "--output", output, code=1)
        report = json.loads(output.read_text(encoding="utf-8"))
        assert report == dict(scripts=2, items=[dict(item, script=2)],
                              issues=[dict(script=1, reason="invalid_json")])
        for payload in ["[{}" + ",{}" * 10000 + "]", '{"data":[0' + ",0" * 100000 + "]}"]:
            html.write_text(f'<script type="application/ld+json">{payload}</script>', encoding="utf-8")
            run(html, "--output", output, code=2)
            assert json.loads(output.read_text(encoding="utf-8")) == report

    visits = []

    class Fixture(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            visits.append(self.path)
            node = {"@type": "NewsArticle", "@context": origin + "/context", "headline": "Été"}
            body = (f'<script type="application/ld+json">{json.dumps(node)}</script>'
                    f'<script type="application/ld+json" src="{origin}/data"></script>').encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with http.server.HTTPServer(("127.0.0.1", 0), Fixture) as server:
        origin = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            report = run(origin + "/article", "--type", "NewsArticle", "--timeout-ms", "3000", code=1)
            assert report["items"][0]["value"]["headline"] == "Été"
            assert report["issues"] == [dict(script=2, reason="external")]
            assert visits == ["/robots.txt", "/article"], visits
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main(sys.argv[1])
