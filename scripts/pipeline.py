#!/usr/bin/env python3
"""Test independent workers, a loopback coordinator, and native crawls with no outside network."""

import asyncio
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
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.store import Queue
from pipeline.worker import Slot, attempt, middleware, read_frame, spawn, worker as run_worker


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


def protocol(exe, env, plan, server):
    seed = dict(plan["crawl"], schema=plan["schema"], url=server.url + "/safe")
    lines = [dict(id=1, seed=seed), dict(id=2, seed=dict(seed, cookies="untrusted")),
             dict(id=3, seed=dict(seed, url=server.url + "/partial")), dict(id=4, seed=seed)]
    # Several commands in one pipe read, including a rejection and a partial
    # result. Counters, verification failures and deduplication must not leak.
    wire = b"".join(json.dumps(line).encode() + b"\n" for line in lines)
    result = subprocess.run([exe, "worker"], env=env, input=wire, capture_output=True,
                            check=True, timeout=15)
    frames = [json.loads(line) for line in result.stdout.splitlines()]
    assert [frame["id"] for frame in frames] == [1, 1, 2, 3, 3, 4, 4], frames
    assert frames[2]["error"] and frames[2]["summary"]["pages"] == 0
    assert frames[4]["error"] and frames[4]["summary"]["rejected"] == 1
    assert frames[1]["summary"] == frames[-1]["summary"] and not frames[-1]["error"]
    assert frames[0]["row"] == frames[-2]["row"] and server.counts["/safe"] == 2
    for invalid in (b"\xff\n", b" " * 131073 + b"\n", wire[:15],
                    b'{"id":1,"id":2}\n', b'{"id":1,"sessions":[]}\n'):
        result = subprocess.run([exe, "worker"], env=env, input=invalid,
                                capture_output=True, timeout=5)
        assert result.returncode == 2 and not result.stdout, result
    return frames[:2]


async def interruptions(exe, queue, frames):
    params = {"hooks": middleware([])[0]}
    job = queue.call("claim", params)
    original = job["url"]
    slot = Slot(exe, True, [])
    children = []
    events = []

    async def call(action, payload):
        events.append((action, payload))
        return {"accepted": action != "renew"}

    async def broken(body, *, timeout=5, coordinator=call):
        async def replacement(*args, **kwargs):
            child = await spawn(sys.executable, "-u", "-c", "import sys,time;sys.stdin.readline();" + body,
                                persistent=True)
            children.append(child)
            return child

        with patch("pipeline.worker.spawn", replacement):
            await attempt(coordinator, slot, job, timeout)
        assert slot.process is None and children[-1].returncode is not None

    # Feed a verified row followed by a mismatched summary, an abrupt EOF,
    # or a late frame for another attempt. No provisional row can commit.
    row, summary = frames
    for fault in ("wrong count", "eof", "wrong id"):
        request_id = slot.request_id + 1
        body = f"print({json.dumps(dict(row, id=request_id))!r});"
        if fault != "eof":
            end = dict(summary, id=request_id)
            if fault == "wrong count":
                end["summary"] = dict(end["summary"], emitted=2)
            else:
                end["id"] = 99
            body += f"print({json.dumps(end)!r});"
        await broken(body)
        assert events[-1][0] == "fail" and events[-1][1]["retry"], events

    # A matching summary cannot certify a row that contradicts its checks.
    valid = row["row"]
    sku, title, price = valid["checks"]
    absent = dict(price, status="absent", value="")
    missing = dict(valid, data=dict(valid["data"], price=None), checks=[sku, title, absent])
    for invalid in [
        dict(valid, key="wrong-key"),
        dict(valid, data=dict(valid["data"], sku="wrong-sku")),
        dict(valid, data=dict(valid["data"], price=None)),
        dict(valid, data=dict(valid["data"], price=30)),
        dict(valid, checks=[dict(sku, status="absent", value=""), title, price],
             data=dict(valid["data"], sku=None)),
        missing,
    ]:
        request_id = slot.request_id + 1
        await broken(f"print({json.dumps(dict(row, id=request_id, row=invalid))!r});"
                     f"print({json.dumps(dict(summary, id=request_id))!r})")
        assert events[-1][0] == "fail" and events[-1][1]["retry"], events

    # A null projection is valid when an optional field is absent.
    schema = job["plan"]["schema"]
    fields = [dict(f, required=False) if f["name"] == "price" else f for f in schema["fields"]]
    optional = dict(job, plan=dict(job["plan"], schema=dict(schema, fields=fields)))
    stream = asyncio.StreamReader()
    stream.feed_data(json.dumps(dict(row, row=missing)).encode() + b"\n")
    assert await read_frame(stream, row["id"], 0, optional) == (missing, None)

    await broken('print("x"*1048577);time.sleep(15)')
    assert events[-1][0] == "fail" and events[-1][1]["retry"]
    await broken("time.sleep(15)", timeout=0.2)
    assert events[-1][1]["error"] == "seed timeout" and events[-1][1]["retry"]
    await broken("time.sleep(15)")
    assert events[-1][0] == "renew" and all(action != "finish" for action, _ in events)
    async def slow_renewal(action, payload):
        assert action == "renew"
        # The deadline must stop the child even while this reply is pending.
        await asyncio.wait_for(children[-1].wait(), timeout=3)
        return {"accepted": False}

    await broken("time.sleep(15)", timeout=1.5, coordinator=slow_renewal)

    # A coordinator cannot turn either execution mode into a file reader.
    invalid_plan = dict(job["plan"], crawl={"cookies": "/tmp/unsafe"})
    invalid = SimpleNamespace(call=lambda *_: dict(job, plan=invalid_plan))
    for persistent in (True, False):
        forbidden = Slot(exe, persistent, [])
        with patch("pipeline.worker.spawn") as launch:
            try:
                await run_worker(invalid, forbidden, params["hooks"], SimpleNamespace(timeout=1))
                raise AssertionError("accepted a filename from the coordinator")
            except ValueError as exc:
                assert "expected object" in str(exc)
            launch.assert_not_called()

    # Replace the broken child and reuse exactly one live process. No files
    # are created on the persistent path.
    try:
        with patch("pipeline.worker.tempfile.TemporaryDirectory", side_effect=AssertionError):
            await attempt(call, slot, job, 10)
            child = slot.process
            assert child is not None and events[-1][0] == "finish"
            await attempt(call, slot, dict(job, url=original + "-again"), 10)
            assert slot.process is child and events[-1][1]["records"][0]["key"] == "SAFE-AGAIN"
    finally:
        await slot.close()
    assert child.returncode == 0


def main(binary):
    exe = Path(binary).resolve(strict=True)
    barrier = threading.Barrier(2)
    with tempfile.TemporaryDirectory() as directory, fixture(barrier) as left, fixture(barrier) as right:
        env = dict(os.environ, SPIDER_PIPELINE_TOKEN=secrets.token_hex(32), NO_PROXY="*", no_proxy="*")
        path = Path(directory, "plan.json")
        db = Path(directory, "run.db")
        base = [sys.executable, "-m", "pipeline"]
        worker = ["work", "--persistent", "--spider", exe, "--workers", "1"]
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
        hooks.write_text('''import asyncio
async def process(data, source, key):
    if key == "TWO":
        # Stay busy longer than a whole lease. Another slot is polling.
        await asyncio.sleep(3.25)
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
            coordinator.stdout.close()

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

        frames = protocol(exe, env, plan, left)
        db = Path(directory, "interruptions.db")
        init(left.url + "/safe")
        asyncio.run(interruptions(exe, Queue(db), frames))
        assert not run("export", db)

        db = Path(directory, "failed.db")
        init(left.url + "/blocked", left.url + "/partial")
        run(*worker, db, code=1)
        assert left.counts["/blocked"] == 0 and not run("export", db)
        report = status()
        assert report["failed"] == 2 and report["attempts"] == 2, report
        assert "Robots" in report["errors"][0]["error"]

        # Keep a worker online while new seeds arrive. Duplicates can raise
        # pending priority but never reset completed work.
        db = Path(directory, "append.db")
        init(left.url + "/initial")
        with subprocess.Popen([*base, *worker, db, "--idle-timeout", "2"], cwd=ROOT, env=env) as live:
            deadline = time.monotonic() + 10
            while Queue(db).status()["done"] != 1:
                assert time.monotonic() < deadline and live.poll() is None
                time.sleep(0.05)
            path.write_text(json.dumps([dict(url=left.url + "/late"), dict(url="file:///etc/hosts")]))
            run("enqueue", db, path, code=2)
            assert status()["queued"] == 0
            path.write_text(json.dumps([dict(url=left.url + "/initial", priority=20),
                                        dict(url=left.url + "/late"),
                                        dict(url=left.url + "/late#anchor", priority=5)]))
            run("enqueue", db, path)
            assert live.wait(timeout=10) == 0
        assert status()["done"] == status()["attempts"] == 2 and left.counts["/initial"] == 1
        assert left.counts["/late"] == 1
        with sqlite3.connect(db) as conn:
            assert conn.execute("SELECT priority FROM seeds ORDER BY id").fetchall() == [(0,), (5,)]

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
        run("work", db, "--spider", exe, code=1)
        assert status()["attempts"] == 4 and status()["records"] == 1
        with sqlite3.connect(db) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        print("pipeline checks passed (persistent and one-shot workers, coordinator, enqueue, leases, restarts)")


if __name__ == "__main__":
    main(sys.argv[1])
