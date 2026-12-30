#!/usr/bin/env python3
"""Run the offline renderer smoke tests with python3 scripts/render.py ./spider."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = "renderer/render.mjs"


class Trap(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests.append(self.path)
        self.send_error(403)

    def log_message(self, *args):
        pass


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 scripts/render.py ./spider | --adapter-only")
    adapter_only = sys.argv[1:] == ["--adapter-only"]
    binary = None if adapter_only else str(Path(sys.argv[1]).resolve(strict=True))
    with tempfile.TemporaryDirectory() as folder, ThreadingHTTPServer(("127.0.0.1", 0), Trap) as server:
        server.requests = []
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        origin = f"http://127.0.0.1:{server.server_port}"
        # No remote inputs. Even the URL for the initial document points
        # at the trap so a real browser navigation will fail the test.
        html = f"""<!doctype html><html data-spider-pending="true">
            <h1>Static</h1>
            <img src="{origin}/image">
            <script src="{origin}/external.js"></script>
            <script>
              const heading = document.querySelector("h1");
              fetch("{origin}/api").then(
                () => heading.textContent = "Unexpected connection",
                () => setTimeout(() => {{
                  heading.textContent = "Rendered ✓";
                  delete document.documentElement.dataset.spiderPending;
                }}, 50)
              );
            </script></html>"""
        broken = '<h1>Static</h1><script>throw new Error("fixture failure")</script>'

        def call(args, *, data=None, success=True):
            proc = subprocess.run(args, cwd=ROOT, input=data, capture_output=True, timeout=30,
                                  encoding="utf-8", env=dict(os.environ, NO_PROXY="*", no_proxy="*"))
            assert (proc.returncode == 0) == success, (args, proc.returncode, proc.stderr)
            if not success:
                assert not proc.stdout.strip() and "render" in proc.stderr.lower(), proc
                assert "fixture failure" not in proc.stderr
            return proc.stdout

        def render(source, timeout=15000, **kwargs):
            payload = dict(html=source, url=origin + "/document", timeout=timeout)
            return call(["node", "--", ADAPTER], data=json.dumps(payload), **kwargs)

        try:
            assert "<h1>Rendered ✓</h1>" in render(html)
            render(broken, success=False)
            render("<script>Promise.reject(new Error('fixture failure'))</script>", success=False)
            render("x" * (2 * 1024 * 1024 + 1), success=False)
            render("<body><script>document.body.textContent='x'.repeat(2097153)</script>", success=False)
            render('<html data-spider-pending="true"><h1>Unfinished</h1>', timeout=2500, success=False)
            if binary:
                fixture = Path(folder) / "local fixture.html"
                fixture.write_text(html, encoding="utf-8")
                command = [binary, "extract", str(fixture), "--css", "h1"]
                rendered = [*command, "--renderer", ADAPTER]
                assert json.loads(call(command))[0]["data"]["value"] == "Static"
                rows = json.loads(call(rendered))
                assert len(rows) == 1 and rows[0]["ok"] and rows[0]["data"]["value"] == "Rendered ✓", rows
                fixture.write_text(broken, encoding="utf-8")
                call(rendered, success=False)
        finally:
            server.shutdown()
            worker.join()
        assert not server.requests, server.requests
    print("Offline rendering passed" + (" (adapter only)" if adapter_only else " (adapter and CLI)"))


if __name__ == "__main__":
    main()
