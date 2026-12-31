#!/usr/bin/env python3
"""Run with python3 scripts/jsonld.py ./spider. Only loopback is used."""
import http.server
import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path


def frame(html):
    return json.dumps(html, ensure_ascii=False).encode() + b"\n"


def check_batch(executable, example, origin):
    def batch(data, *args, code=0):
        proc = subprocess.run([executable, "batch", "jsonld", *args], input=data,
                              capture_output=True, timeout=20)
        assert proc.returncode == code, (args, proc.returncode, proc.stderr)
        assert not proc.stdout or proc.stdout.endswith(b"\n")
        return proc.stdout.splitlines(keepends=True)

    def script(body):
        return f'<script type="application/ld+json">{body}</script>'

    offer = ("--type", "Offer")
    sample = example.read_text(encoding="utf-8")
    precise = script('{"@context":{"x":{"@type":"Offer"}},"a/~b":[{"@type":["Offer",'
                     '"https://schema.org/Offer"],"price":9.00,"sku":123456789012345678901234567890}]}')
    partial = (script("") + script("broken") + script('{"@graph":[{},false]}')
               + script(r'{"k":1,"\u006b":2}') + script('{"@type":1}')
               + f'<script type="application/ld+json" src="{origin}/data"></script>' + precise)
    large = script(json.dumps({"@type": "Offer", "name": "東京\n" * 3000}, ensure_ascii=False))
    empty = b'{"ok":false,"jsonld":{"scripts":0,"items":[],"issues":[]}}\n'

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "input.html"

        def reference(html, *args, code):
            # Preserve the exact numeric spelling and every field of the original report.
            path.write_text(html, encoding="utf-8")
            result = subprocess.run([executable, "jsonld", path, *args], capture_output=True, timeout=20)
            assert result.returncode == code, (args, result.returncode, result.stderr)
            if code == 2:
                assert not result.stdout
                return b'{"ok":false,"error":"limit"}\n'
            assert result.stdout.endswith(b"}\n")
            return (b'{"ok":' + (b"false" if code else b"true")
                    + b',"jsonld":' + result.stdout[:-1] + b"}\n")

        root = reference(sample, code=0)
        good = reference(sample, *offer, code=0)
        assert batch(b"") == batch(b"", *offer) == []
        assert batch(b"", "--type", " Offer", code=2) == []
        assert batch(frame(sample) * 2) == [root, root]
        assert batch(frame(sample) * 2, *offer) == [good, good]
        assert batch(frame(sample), "--type", "offer", code=1) == [
            reference(sample, "--type", "offer", code=1)]
        pages = [(precise, 0), (partial, 1), ("", 1), (large, 0), (sample, 0)]
        expected = [reference(html, *offer, code=code) for html, code in pages]
        assert b'"price":9.00' in expected[0] and b"/a~1~0b/0" in expected[0]
        exact = ("--type", "https://schema.org/Offer")
        assert batch(frame(precise), *exact) == [reference(precise, *exact, code=0)]
        assert len(json.loads(expected[1])["jsonld"]["issues"]) == 6
        assert batch(b"".join(frame(html) for html, _ in pages), *offer, code=1) == expected
        assert batch(frame(str(example)) + frame(origin + "/article"), code=1) == [empty, empty]

        # A hard page limit drops the whole report, even with a valid earlier script.
        for html in [sample + script("{}") * 256, "x" * 2097153,
                     sample + script(json.dumps({"a" * 4096: {"@type": "Offer"}}))]:
            limited = reference(html, *offer, code=2)
            assert batch(frame(html) + frame(sample), *offer, code=1) == [limited, good]

    # A bad input line cannot change the stream's projection or script numbering.
    bad = [b'{"type":"Product"}\n', b'"\\uD800"\n', b'"\xff"\n', b'"x" 1\n', b'\n']
    failures = ["expected_string", "invalid_json", "invalid_utf8", "invalid_json", "invalid_json"]
    replies = batch(b"".join(bad) + frame(sample)[:-1] + b"\r\n", *offer, code=1)
    assert [json.loads(line) for line in replies[:-1]] == [dict(ok=False, error=e) for e in failures]
    assert replies[-1] == good
    assert batch(frame(sample) + b'"unfinished"', *offer, code=2) == [good]
    wire = frame(sample)[:-1].rjust(4 * 1024**2)
    assert batch(wire + b"\r\n", *offer) == [good]
    assert batch(wire + b" \n", *offer, code=2) == []
    for args in [("--type",), ("Offer",), ("--type", ""), ("--type", " Offer"), ("--type", "Offer "),
                 ("--type", "é" * 4097), ("--type", "--main"), ("--type", "Offer", "--type", "X"),
                 ("--output", "unused"), ("--repair-html",), ("--renderer", "unused")]:
        assert batch(frame(sample), *args, code=2) == []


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
            check_batch(executable, example, origin)
            assert not visits, visits
            report = run(origin + "/article", "--type", "NewsArticle", "--timeout-ms", "3000", code=1)
            assert report["items"][0]["value"]["headline"] == "Été"
            assert report["issues"] == [dict(script=2, reason="external")]
            assert visits == ["/robots.txt", "/article"], visits
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main(sys.argv[1])
