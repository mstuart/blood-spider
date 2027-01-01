#!/usr/bin/env python3
"""Check interactive browser sessions through the JSON Lines CLI and MCP SDK."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
from http.server import ThreadingHTTPServer

from browser import RULES, Site

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as folder, ThreadingHTTPServer(("127.0.0.1", 0), Site) as site, \
            ThreadingHTTPServer(("127.0.0.1", 0), Site) as trap:
        origin = f"http://127.0.0.1:{site.server_port}"
        other = f"http://127.0.0.1:{trap.server_port}"
        for server in (site, trap):
            server.remote = other
            server.rules = RULES
            server.requests = []
            server.times = []
            server.robots_status = 200
            threading.Thread(target=server.serve_forever, daemon=True).start()

        env = dict(os.environ, NO_PROXY="*", no_proxy="*")
        first = Path(folder) / "first.json"
        second = Path(folder) / "second.json"

        def cli(*commands, flags=(), success=True, url=origin):
            proc = subprocess.run(
                ["node", "renderer/session.mjs", "--browser-origin", url, *flags],
                cwd=ROOT, capture_output=True, encoding="utf8", timeout=40, env=env,
                input="".join(json.dumps(c) + "\n" for c in commands),
            )
            assert (proc.returncode == 0) == success, (proc.returncode, proc.stderr)
            assert "sensitive" not in proc.stderr
            return [json.loads(line) for line in proc.stdout.splitlines()]

        start = dict(op="open", url=origin + "/start")
        capture = dict(op="capture")
        close = dict(op="close")
        try:
            cli(start, success=False, url=origin + "/unexpected")
            cli(start, success=False, url=origin + "?unexpected")
            cli(dict(op="open", url=other), success=False)
            cli(dict(start, savePath="sensitive"), success=False)
            cli(start, flags=["--session-ms", "300001"], success=False)
            assert not site.requests
            expired = Path(folder) / "expired.json"
            cli(start, flags=["--session-ms", "20", "--state-out", expired], success=False)
            assert not expired.exists()
            tab = dict(op="open", url=origin + "/tab")
            opened, status, before_reload, reloaded, after_reload, _, pages, discarded = cli(
                tab, dict(op="status"), dict(op="extract", selector="p"), dict(op="reload"),
                dict(op="extract", selector="p"), dict(op="navigate", url=origin + "/pager"),
                dict(op="collect", selector="p", loadMore="button", pageMarker="button",
                     pageAttr="data-page", limit=2), dict(close, save=False),
                flags=["--state-out", first],
            )
            assert all(item["session"] == opened["session"] for item in
                       (status, before_reload, reloaded, after_reload, pages))
            assert 0 < status["expiresInMs"] <= 300000 and status["remaining"] == 62
            assert before_reload["values"] == ["new1"] and after_reload["values"] == ["new2"]
            assert pages["url"] == origin + "/pager?page=3" and pages["values"] == ["Ink", "Pen"]
            assert pages["rounds"] == 2 and pages["stopReason"] == "limit"
            assert discarded == dict(closed=True, saved=False) and not first.exists()
            timed_out = cli(tab, dict(op="wait", selector="p", attr="title", value="sensitive",
                                       timeoutMs=120), close, flags=["--state-out", first], success=False)
            assert len(timed_out) == 1 and not first.exists()
            opened, page, saved = cli(start, dict(capture, screenshot=True), close,
                                      flags=["--block", "media,image", "--state-out", first])
            assert opened["session"] == page["session"] and page["png"].startswith("iVBOR")
            assert saved == dict(closed=True, saved=True)
            assert not first.stat().st_mode & 0o077
            assert all("body" not in item for item in page["network"])
            before = len(site.requests)
            cli(start, flags=["--state-out", first], success=False)
            cli(start, flags=["--state-in", first], url=other, success=False)
            first.chmod(0o644)
            cli(start, flags=["--state-in", first], success=False)
            first.chmod(0o600)
            assert len(site.requests) == before
            subprocess.run(["node", "bridge/session-test.mjs", origin, other, folder],
                           cwd=ROOT, env=env, check=True, timeout=90)
            assert not second.stat().st_mode & 0o077
            opened, page, closed = cli(dict(op="open", url=origin + "/session"), capture, close,
                                       flags=["--capture", "off", "--state-in", second])
            assert "<h1>shared</h1><p>blue</p>" in page["html"] and not page["network"]
            assert not set(site.requests) & {"/private", "/private/block.js", "/mutate", "/large.jpg",
                                             "/api?no=1", "/test-secret", "/%70rivate"}
            assert not trap.requests
        finally:
            site.shutdown()
            trap.shutdown()
    print("Passed session CLI, file permissions, expiry, origin, robots and resource checks")


if __name__ == "__main__":
    main()
