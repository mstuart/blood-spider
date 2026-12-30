#!/usr/bin/env python3
"""Build the native request example and check its public API on loopback."""

from collections import Counter
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from urllib.parse import parse_qs

from request import Service


class Pages(Service):
    def do_GET(self):
        if self.path != "/page":
            return self.respond()
        html = b"<h1>Field notes</h1>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(html)))
        self.send_header("X-Item", "one")
        self.send_header("X-Item", "two")
        self.end_headers()
        self.wfile.write(html)


def build(workspace):
    root = Path(__file__).resolve().parents[1]
    shutil.copytree(root / "src", workspace / "src")
    shutil.copyfile(root / "package.lock", workspace / "package.lock")
    manifest = (root / "package.blood").read_text()
    (workspace / "package.blood").write_text(
        "".join(line for line in manifest.splitlines(True) if not line.strip().startswith("toolchain:"))
    )
    (workspace / "workspace.blood").write_text(
        'Workspace { members: [".", "examples/requests"], toolchain: "0.0.27" }\n'
    )
    app = Path("examples/requests")
    shutil.copytree(root / app / "src", workspace / app / "src")
    shutil.copyfile(root / app / "package.blood", workspace / app / "package.blood")
    binary = workspace / ("client.exe" if sys.platform == "win32" else "client")
    subprocess.run(["blood", "build", "requests.main", "--dev", "--offline", "--frozen", "-o", binary],
                   cwd=workspace, check=True)
    return binary


def exercise(binary, host):
    origin = f"http://127.0.0.1:{host.server_port}"
    host.other = f"http://localhost:{host.server_port}/offsite"

    def run(mode, code=0, error=""):
        result = subprocess.run([binary, origin, mode], capture_output=True, text=True, timeout=8,
                                env=dict(os.environ, NO_PROXY="*", no_proxy="*"))
        assert result.returncode == code and result.stderr.strip() == error, result
        if code:
            assert not result.stdout
        return result.stdout.strip()

    run("invalid", 2, "CrawlError.Options")
    assert not host.hits
    assert run("page") == "Field notes"
    echo = run("echo")
    assert echo.startswith("POST 0 ")
    data = json.loads(echo.split(" ", 2)[2])
    assert data["token"] == "private-test" and data["query"] == {"query": ["A + B"]}
    assert parse_qs(data["body"]) == {"title": ["A & B"]}
    assert data["media"] == "application/x-www-form-urlencoded"
    resent = run("resend")
    assert resent.startswith("POST 1 ")
    assert json.loads(json.loads(resent.split(" ", 2)[2])["body"]) == {"quantity": 2}
    assert run("cookie").startswith("GET 0 ")
    run("missing", 1, "HTTP 404")
    run("jump", 1, "HTTP 303")
    run("write", 1, "HTTP 503")
    run("locked", 2, "CrawlError.Robots")
    run("elsewhere", 2, "CrawlError.Redirect")
    run("large", 2, "CrawlError.Limit")
    assert not host.hits["/private"] and not host.hits["/offsite"]
    assert host.hits["/write"] == 1 and host.hits["/robots.txt"]
    assert all(not msg["body"] and not msg["token"] and not msg["cookie"]
               for path, msg in host.requests if path == "/robots.txt")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, ThreadingHTTPServer(("127.0.0.1", 0), Pages) as service:
        client = build(Path(folder))
        service.hits = Counter()
        service.requests = []
        threading.Thread(target=service.serve_forever, daemon=True).start()
        try:
            exercise(client, service)
        finally:
            service.shutdown()
    print("Native request API checks passed")
