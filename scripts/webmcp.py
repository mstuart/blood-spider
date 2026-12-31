#!/usr/bin/env python3
"""Check the origin-limited stdio server using python3 scripts/webmcp.py ./spider."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import itertools
import json
import os
import subprocess
import sys
import threading

from interactive import request


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.visits.append((self.path, self.headers.get("Cookie")))
        if self.path == "/robots.txt":
            body = "User-agent: *\nDisallow: /closed"
        else:
            body = f'<h1>{self.path}</h1><a href="link">anchor</a>'
        if self.path in ("/offsite", "/redirect"):
            self.send_response(302)
            self.send_header("Location", self.server.other if self.path == "/offsite" else "/closed")
        else:
            self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Set-Cookie", "probe=1; Path=/")
        self.end_headers()
        self.wfile.write(body.encode())


def session(proc, host, base):
    ids = itertools.count(1)
    request(proc, next(ids), "initialize", protocolVersion="2025-06-18", capabilities={},
            clientInfo={"name": "local-check", "version": "1.0"})
    request(proc, None, "notifications/initialized")
    tools = request(proc, next(ids), "tools/list")["tools"]
    assert {tool["name"] for tool in tools} == {
        "spider_extract", "spider_compare", "spider_read", "spider_fetch", "spider_fetch_batch"
    }

    def call(error=False, **arguments):
        name = "spider_fetch_batch" if "urls" in arguments else "spider_fetch"
        result = request(proc, next(ids), "tools/call", name=name, arguments=arguments)
        assert result.get("isError", False) == error, result
        if not error:
            return json.loads(result["content"][0]["text"])

    url = base + "/one"
    call(error=True, urls=[url, host.other])
    call(error=True, urls=[url] * 5)
    call(error=True, url=base + ".invalid/")
    call(error=True, url=base.replace("http:", "https:"))
    call(error=True, url="file:///etc/passwd")
    call(error=True, url=url, css="h1", xpath="//h1")
    for key in ["headers", "renderer", "method", "cookies", "state"]:
        call(error=True, url=url, **{key: "unused"})
    assert not host.visits
    assert call(url=url)["html"].startswith("<h1>/one")
    pair = call(urls=[url, base + "/two"], css="h1")
    assert [v["values"] for v in pair] == [["/one"], ["/two"]]
    assert call(url=url, xpath="//a", attr="href")["values"] == ["link"]
    schema = {"fields": [{"name": "heading", "css": "h1"}]}
    assert call(url=url, schema=schema)["rows"][0]["data"] == {"heading": "/one"}
    for path in ["/closed", "/redirect", "/offsite"]:
        call(error=True, url=base + path)
    # Eight attempts consumed, including the blocked pages.
    for _ in range(3):
        assert len(call(urls=[url] * 4)) == 4
    before = len(host.visits)
    call(error=True, url=url)
    assert len(host.visits) == before
    assert all(path != "/closed" and cookie is None for path, cookie in host.visits)
    offline = request(proc, next(ids), "tools/call", name="spider_extract",
                      arguments=dict(html="<h1>offline</h1>", schema=schema))
    assert json.loads(offline["content"][0]["text"])[0]["data"] == {"heading": "offline"}
    read = request(proc, next(ids), "tools/call", name="spider_read",
                   arguments=dict(html=f"<nav>Links</nav><main><h1>Title</h1><img src='{url}'></main>",
                                  mode="main_markdown"))
    assert json.loads(read["content"][0]["text"]) == {"ok": True, "markdown": "# Title\n"}
    assert len(host.visits) == before
    proc.stdin.close()
    assert proc.wait(timeout=3) == 0 and not proc.stderr.read() and not proc.stdout.read()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Page) as host, \
            ThreadingHTTPServer(("127.0.0.1", 0), Page) as other:
        base = "http://127.0.0.1:%d" % host.server_port
        host.other = "http://127.0.0.1:%d/destination" % other.server_port
        for server in (host, other):
            server.visits = []
            threading.Thread(target=server.serve_forever, daemon=True).start()
        args = [sys.argv[1], "mcp", "--origin"]
        try:
            for invalid in [base + "/restricted", base + "?q=x", "file://local"]:
                failed = subprocess.run(args + [invalid], input=b"", capture_output=True, timeout=3)
                assert failed.returncode == 2 and not failed.stdout
            with subprocess.Popen(args + [base], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=dict(os.environ, NO_PROXY="*", no_proxy="*")) as proc:
                try:
                    session(proc, host, base)
                finally:
                    if proc.poll() is None:
                        proc.kill()
            assert not other.visits
        finally:
            host.shutdown()
            other.shutdown()
    print("Origin-limited MCP checks passed")
