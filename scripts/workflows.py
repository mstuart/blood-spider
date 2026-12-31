#!/usr/bin/env python3
"""Verify interactive, streaming, XML and Markdown workflows against a local site."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import threading
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
EXE = str(Path(sys.argv[1]).resolve(strict=True))
ENV = dict(os.environ, NO_PROXY="*", no_proxy="*")


def run(*args, code=0):
    result = subprocess.run([EXE, *args], cwd=ROOT, capture_output=True, env=ENV, timeout=20)
    assert result.returncode == code, (args, result.returncode, result.stderr)
    return result.stdout


def receive(proc):
    ready, _, _ = select.select([proc.stdout], [], [], 6)
    assert ready, "No data available while the session was open"
    return json.loads(proc.stdout.readline())


def offline():
    for sample, kind in (("sitemap.xml", "sitemap"), ("rss.xml", "feed"), ("atom.xml", "feed"), ("pages.csv", "csv")):
        seeds = run("seeds", "examples/import/" + sample, "--from", kind)
        assert json.loads(seeds) == ["https://example.org/catalog/a", "https://example.org/catalog/b"]
    feed = "examples/import/relative.xml"
    base = "https://example.org/feeds/latest.xml"
    assert json.loads(run("seeds", feed, "--from", "feed", "--base-url", base)) == [
        "https://example.org/catalog/a", "https://example.org/catalog/sale/b"
    ]
    assert not run("seeds", feed, "--from", "feed", code=2)
    assert not run("seeds", feed, "--from", "feed", "--base-url", "https://user@example.org/", code=2)
    assert not run("seeds", "examples/import/pages.csv", "--from", "csv", "--base-url", base, code=2)
    run("seeds", "examples/import/pages.csv", "--from", "invalid", code=2)
    with subprocess.Popen([EXE, "shell", "examples/original.html"], cwd=ROOT,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as cli:
        try:
            for command, expected in (("css h1::text", ["Field Notes"]),
                                      ("xpath //article/@data-sku", ["FN-01"]),
                                      ("css [", None),
                                      ('{"steps":[{"css":"h1"}]}', ["Field Notes"])):
                cli.stdin.write((command + "\n").encode())
                cli.stdin.flush()
                reply = receive(cli)
                if expected is None:
                    assert "error" in reply, reply
                else:
                    assert reply == {"count": len(expected), "values": expected}, reply
            cli.stdin.write(b"quit\n")
            cli.stdin.flush()
            assert cli.wait(timeout=5) == 0 and not cli.stderr.read()
        finally:
            if cli.poll() is None:
                cli.kill()

    xml = run("extract", "examples/changed.html", "--schema", "examples/product.json", "--format", "xml", code=1)
    parsed = ElementTree.fromstring(xml)
    assert parsed.find("row").get("ok") == "false"
    price = parsed.find("row/field[@name='price']")
    assert price.get("status") == "conflict" and price.text is None
    assert b"29.00" not in xml and b"49.00" not in xml
    assert b"# Field Notes" in run("markdown", "examples/original.html")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "escaped.html"
        path.write_text("<b>Tea &amp; cake &lt;today&gt;</b>", encoding="utf-8")
        result = ElementTree.fromstring(run("extract", path, "--css", "b", "--format", "xml"))
        assert result.find("row/field").text == "Tea & cake <today>"


class Local(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.seen.append(self.path)
        body = "<h1>One</h1><a href='/skip'>Skip</a><a rel=next href='/two'>Next</a>"
        if self.path == "/robots.txt":
            body = "User-agent: *\nDisallow: /private\n"
        if self.path == "/two":
            assert self.server.gate.wait(12), "Page one was buffered instead of streamed"
            body = "<h1>Two</h1>"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
        self.end_headers()
        self.wfile.write(body.encode())


def streaming():
    with ThreadingHTTPServer(("127.0.0.1", 0), Local) as site, tempfile.TemporaryDirectory() as tmp:
        site.seen, site.gate = [], threading.Event()
        worker = threading.Thread(target=site.serve_forever, daemon=True)
        worker.start()
        try:
            base = f"http://127.0.0.1:{site.server_port}/"
            state = str(Path(tmp) / "state.json")
            args = ["crawl", base, "--css", "h1", "--stream", "--auto-throttle", "--delay-ms", "0",
                    "--follow", "a[rel=next]", "--state", state]
            with subprocess.Popen([EXE, *args], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                try:
                    first = receive(proc)
                    assert first["data"]["value"] == "One" and proc.poll() is None
                    site.gate.set()
                    second = receive(proc)
                    assert second["data"]["value"] == "Two"
                    assert proc.wait(timeout=5) == 0 and not proc.stderr.read()
                finally:
                    site.gate.set()
                    if proc.poll() is None:
                        proc.kill()
            assert site.seen == ["/robots.txt", "/", "/two"], site.seen
            content = run("crawl", base, "--format", "markdown", "--delay-ms", "0", "--follow", "a[rel=next]").decode()
            assert "# One" in content and "# Two" in content and content.count("Source <") == 2 and "---" in content
            assert [json.loads(row) for row in run(*args, "--resume").splitlines()] == [first, second]
            assert not run(*args, "--format", "csv", code=2)
            assert not run(*args, "--output", str(Path(tmp) / "file"), code=2)
            assert not run("crawl", base, "--resume", "--state", state, code=2)
            assert not run("crawl", base, "--follow", "[", code=2)
        finally:
            site.shutdown()
            worker.join()


if __name__ == "__main__":
    offline()
    streaming()
    print("Shell, XML, Markdown, incremental JSONL and checkpoint compatibility passed")
