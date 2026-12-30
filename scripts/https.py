#!/usr/bin/env python3
"""Run python3 scripts/https.py ./spider ./spider-pool against a private TLS fixture."""

import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool.test import FRAME, PAGE, ROBOTS, Fixture, environment, tls_server


class Origin(Fixture):
    def respond(self, site, path):
        status, headers = 200, {}
        body = f"<title>{path}</title>".encode()
        if path == "/robots.txt":
            body = site.policy
        elif path == "/index":
            body = b'<a href="/jump">one</a><a href="/blocked">no</a><a href="/two">two</a>'
        elif path in ("/jump", "/forbidden", "/escape"):
            status = 302
            headers["Location"] = {
                "/jump": "/one", "/forbidden": "/blocked", "/escape": "https://127.0.0.1:1/private"
            }[path]
        elif path == "/partial":
            status = 206
        elif path in ("/slow", "/first", "/second"):
            return super().respond(site, path)
        elif path == "/parallel":
            body = b'<a href="/first">first</a><a href="/second">second</a>'
        elif path == "/large":
            body = b"x" * (PAGE + 1)
        elif path == "/retry" and sum(p == path for p, _, _ in site.clients) == 1:
            status = 503
            headers["Retry-After"] = "0"

        if path in ("/index", "/one", "/bad", "/expanded") or (path == "/robots.txt" and site.compress):
            if path == "/expanded":
                body = b"x" * (PAGE + 1)
            headers["Content-Encoding"] = "gzip"
            body = gzip.compress(body)
            if path == "/bad":
                body = body[:-4]
        elif path == "/two":
            headers["Content-Encoding"] = "deflate"
            body = zlib.compress(body)

        self.send_response(status)
        self.send_header("Content-Type", "text/plain" if path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)


def main():
    binary, pool = [str(Path(p).resolve(strict=True)) for p in sys.argv[1:]]
    with tempfile.TemporaryDirectory() as tmp, tls_server(Origin) as site:
        site.policy = b"User-agent: *\nDisallow: /blocked\n"
        site.compress = False

        def call(action, path, *options, program=pool, trusted=True, error=None, retries=0, http=False):
            site.clients.clear()
            url = site.url.replace("https:", "http:") if http else site.url
            args = [binary, action, url + path, "--delay-ms", "0", "--retries", str(retries), *options]
            env = environment(HOME=tmp)
            if program:
                args.extend(["--https-pool", program])
                env["PATH"] = tmp  # No curl executable is available for a fallback.
            if trusted:
                env["CURL_CA_BUNDLE"] = site.ca
            proc = subprocess.run(args, cwd=tmp, env=env, timeout=12, capture_output=True, text=True)
            if error:
                assert proc.returncode == 2 and not proc.stdout, (path, proc.returncode, proc.stderr)
                assert error in proc.stderr, (path, error, proc.stderr)
                assert all(s not in proc.stderr for s in (site.url, tmp, "private-marker"))
            else:
                assert proc.returncode == 0, (path, proc.returncode, proc.stderr)
            return proc.stdout.strip()

        def check_connections(paths, sockets=1):
            assert [p for p, _, _ in site.clients] == ["/robots.txt", *paths], site.clients
            assert len({peer for _, peer, _ in site.clients}) == sockets, site.clients

        # The default HTTPS path starts a new curl command per URL.
        assert call("fetch", "/plain", program=None) == "<title>/plain</title>"
        check_connections(["/plain"], 2)
        site.compress = True
        assert call("fetch", "/jump") == "<title>/one</title>"
        check_connections(["/jump", "/one"])
        assert all(h["Accept-Encoding"] == "gzip, deflate" for _, _, h in site.clients)
        assert call("fetch", "/retry", retries=1) == "<title>/retry</title>"
        check_connections(["/retry", "/retry"])

        for stream in (False, True):
            args = ["--stream"] if stream else []
            raw = call("crawl", "/index", "--jobs", "1", *args)
            pages = [json.loads(line) for line in raw.splitlines()] if stream else json.loads(raw)
            assert [p["url"] for p in pages] == [site.url + path for path in ("/index", "/one", "/two")]
            assert [p["html"] for p in pages[1:]] == ["<title>/one</title>", "<title>/two</title>"]
            check_connections(["/index", "/jump", "/one", "/two"])
        pages = json.loads(call("crawl", "/parallel", "--jobs", "2"))
        assert [p["html"] for p in pages[1:]] == ["/first", "/second"]

        call("fetch", "/forbidden", error="Robots")
        check_connections(["/forbidden"])
        call("fetch", "/blocked", error="Robots")
        check_connections([])
        call("fetch", "/escape", error="Redirect")
        check_connections(["/escape"])
        call("fetch", "/partial", error="Status")
        call("fetch", "/bad", error="Content")
        call("fetch", "/large", error="Limit")
        call("fetch", "/expanded", error="Limit")
        call("fetch", "/slow", "--timeout-ms", "250", error="Timeout")
        site.release.set()
        site.policy = b"#" * (ROBOTS + 1)
        call("fetch", "/plain", error="Limit")
        check_connections([])

        call("fetch", "/private-marker", trusted=False, error="Transport")
        assert not site.clients
        call("fetch", "/plain", "--cookies", "jar.txt", error="Option")
        assert not site.clients
        call("fetch", "/plain", http=True, error="Option")
        assert not site.clients

        # The caller must validate the worker's lengths and status before reading data.
        broken = Path(tmp, "broken")
        for payload, error in (
            (b"private-marker", "Transport"),
            (FRAME.pack(0, 200, 0, 0, 0, 0, 0xffffffff), "Limit"),
            (FRAME.pack(0, 999, 0, 0, 0, 0, 0), "Transport"),
            (FRAME.pack(0, 200, 8193, 0, 0, 0, 0), "Transport"),
            (FRAME.pack(1, 200, 0, 0, 0, 0, 0), "Transport"),
        ):
            escaped = "".join(f"\\{b:03o}" for b in payload)
            broken.write_text(f"#!/bin/sh\nread -r batch\nread -r url\nprintf '{escaped}'\n")
            broken.chmod(0o700)
            call("fetch", "/private-marker", program=str(broken), error=error)
            assert not site.clients
    print("HTTPS CLI checks passed")


if __name__ == "__main__":
    main()
