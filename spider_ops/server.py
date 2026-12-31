"""Read-only loopback dashboard. HTTP clients never initiate database reads."""

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .monitor import prometheus

ASSETS = {
    "/": ("index.html", "text/html"),
    "/dashboard.css": ("dashboard.css", "text/css"),
    "/dashboard.js": ("dashboard.js", "text/javascript"),
}


class Handler(BaseHTTPRequestHandler):
    timeout = 2

    def log_message(self, *args):
        pass

    def respond(self, code, payload=b"", mime="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if (
            self.headers.get_all("Host") != [host]
            or self.headers.get_all("Origin", []) not in ([], ["http://" + host])
            or self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin")
        ):
            self.respond(403)
            return
        if self.path in ASSETS:
            filename, mime = ASSETS[self.path]
            self.respond(200, Path(__file__).with_name(filename).read_bytes(), mime)
        elif self.path in ("/status", "/metrics"):
            values = self.server.values
            if values is None:
                self.respond(503)
            elif self.path == "/metrics":
                self.respond(200, prometheus(values), "text/plain; version=0.0.4")
            else:
                self.respond(200, json.dumps(values).encode(), "application/json")
        else:
            self.respond(404)


class Dashboard(HTTPServer):
    values = None

    def handle_error(self, request, client_address):
        # An abandoned connection must not write request details to stderr.
        pass


@contextmanager
def serve(port):
    with Dashboard(("127.0.0.1", port), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()
