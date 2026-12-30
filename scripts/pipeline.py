#!/usr/bin/env python3
"""Test independent workers, a loopback coordinator, and native crawls with no outside network."""

from collections import Counter
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.store import Queue
from pipeline.worker import middleware


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path
        self.server.counts[path] += 1
        if path == "/robots.txt":
            text = "User-agent: *\nDisallow: /blocked\n"
        else:
            if path in ("/one", "/two"):
                self.server.barrier.wait(timeout=8)
            sku = "A" if path == "/duplicate" else path[1:].upper()
            title = "Out" if path == "/drop" else "Field Notes"
            text = f'<article data-sku="{sku}"><h1>{title}</h1><div itemprop="price">29</div></article>'
            if path == "/a":
                text += '<a href="/blocked">No</a><a href="/drop">Skip</a>'
            if path == "/partial":
                text += '<article data-sku="missing-price"><h1>Field Notes</h1></article>'
        self.send_response(200)
        self.send_header("Content-Type", "text/plain" if path == "/robots.txt" else "text/html")
        self.end_headers()
        self.wfile.write(text.encode())


@contextmanager
def fixture(barrier):
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        server.counts = Counter()
        server.barrier = barrier
        server.url = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def main(binary):
    exe = Path(binary).resolve(strict=True)
    barrier = threading.Barrier(2)
    with tempfile.TemporaryDirectory() as directory, fixture(barrier) as left, fixture(barrier) as right:
        env = dict(os.environ, SPIDER_PIPELINE_TOKEN=secrets.token_hex(32), NO_PROXY="*", no_proxy="*")
        path = Path(directory, "plan.json")
        db = Path(directory, "run.db")
        base = [sys.executable, "-m", "pipeline"]
        worker = ["work", "--spider", exe, "--workers", "1"]
        plan = json.loads((ROOT / "examples/pipeline.json").read_text())
        plan.update(crawl=dict(depth=1, limit=3, retries=0, delay_ms=0), lease_seconds=3, max_attempts=2)

        def run(*args, code=0, environment=env):
            result = subprocess.run([*base, *args], env=environment, cwd=ROOT, timeout=25,
                                    text=True, capture_output=True)
            assert result.returncode == code, result
            return result.stdout

        def init(*urls, extra=(), code=0):
            plan["seeds"] = [{"url": url} for url in urls]
            path.write_text(json.dumps(plan))
            return run("init", db, path, *extra, code=code)

        def status():
            return json.loads(run("status", db))

        init(left.url, "file:///dev/null", code=2)
        assert not db.exists()
        hooks = Path(directory, "hook.py")
        hooks.write_text('''async def process(data, source, key):
    assert data["title"] == "field notes"
    return {**data, "tag": "product"}
''')
        extra = ["--middleware", hooks]
        report = init(left.url + "/one", left.url + "/a", right.url + "/two",
                      left.url + "/duplicate", left.url + "/a#fragment", extra=extra)
        assert json.loads(report)["queued"] == 4
        run("init", db, path, code=2)
        run(*worker, db, code=2)
        assert status()["attempts"] == 0
        # The local worker blocks at /one until the remote worker fetches /two.
        coordinator = subprocess.Popen([*base, "serve", db, "--port", "0"], stdout=subprocess.PIPE,
                                       text=True, env=env, cwd=ROOT)
        try:
            url = coordinator.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            remote = [*worker, "--coordinator", url, *extra]
            run(*remote, environment=dict(env, SPIDER_PIPELINE_TOKEN="x" * 48), code=2)
            run(*worker, "--coordinator", "http://example.org:9786", code=2)
            with subprocess.Popen([*base, *worker, db, *extra], cwd=ROOT, env=env) as local:
                run(*remote)
                assert local.wait(timeout=20) == 0
        finally:
            coordinator.terminate()
            coordinator.wait(timeout=5)

        report = status()
        assert report["done"] == 4 and report["attempts"] == 4 and report["records"] == 3, report
        assert report["duplicates"] == report["filtered"] == 1
        assert left.counts == Counter({"/robots.txt": 3, "/one": 1, "/a": 1, "/drop": 1, "/duplicate": 1})
        exported = run("export", db)
        rows = [json.loads(line) for line in exported.splitlines()]
        assert [r["key"] for r in rows] == ["A", "ONE", "TWO"]
        assert all(r["data"]["tag"] == "product" for r in rows)
        run(*worker, db, *extra)
        assert status() == report and run("export", db) == exported

        db = Path(directory, "failed.db")
        init(left.url + "/blocked", left.url + "/partial")
        run("work", db, "--spider", exe, code=1)
        assert left.counts["/blocked"] == 0 and not run("export", db)
        report = status()
        assert report["failed"] == 2 and report["attempts"] == 2, report
        assert "Robots" in report["errors"][0]["error"]

        db = Path(directory, "leases.db")
        init(left.url + "/fresh", left.url + "/next")
        queue = Queue(db)
        params = {"hooks": middleware([])[0]}
        with patch("pipeline.store.time.time") as clock:
            clock.return_value = 10
            old = queue.call("claim", params)
            assert queue.call("claim", params) == {"wait": True}
            clock.return_value = 12
            assert queue.call("renew", old)["accepted"]
            clock.return_value = 14
            assert queue.call("claim", params) == {"wait": True}
            clock.return_value = 16
            new = queue.call("claim", params)
            assert old["id"] == new["id"] and old["token"] != new["token"]
            assert not queue.call("finish", old | dict(records=[], filtered=0))["accepted"]
            record = dict(key="ok", source=new["url"], data={})
            try:
                queue.call("finish", new | dict(records=[record, dict(record, key="")], filtered=0))
                raise AssertionError("accepted a malformed batch")
            except ValueError:
                assert queue.status()["records"] == 0
            clock.return_value = 20
            assert queue.status()["failed"] == 1
            last = queue.call("claim", params)
            assert queue.call("fail", last | dict(error="timeout", retry=True))["accepted"]
            assert queue.call("claim", params) == {"wait": True}
        run(*worker, db, code=1)
        assert status()["attempts"] == 4 and status()["records"] == 1
        with sqlite3.connect(db) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        print("pipeline checks passed (local and remote workers, robots, middleware, leases, atomic commits)")


if __name__ == "__main__":
    main(sys.argv[1])
