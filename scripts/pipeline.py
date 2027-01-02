#!/usr/bin/env python3
"""Test independent workers, a loopback coordinator, and native crawls with no outside network."""

import asyncio
from collections import Counter
from contextlib import contextmanager
from http.client import IncompleteRead
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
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

from pipeline.remote import Handler, Remote, authorization
from pipeline.store import DDL, Queue, initialize
from pipeline.worker import (
    Slot, attempt, middleware, read_frame, read_records, run_timed, spawn, work, worker as run_worker,
)


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path
        self.server.counts[path] += 1
        if path == "/robots.txt":
            if hasattr(self.server, "blocked") and self.server.counts[path] == 1:
                self.connection.settimeout(10)
                self.server.blocked.set()
                try:
                    assert not self.connection.recv(1)
                except ConnectionResetError:
                    pass
                self.server.disconnected.set()
                return
            text = "User-agent: *\nDisallow: /blocked\n"
        else:
            if path in ("/one", "/two"):
                self.server.barrier.wait(timeout=8)
            prices = {"/ten": "10", "/also-ten": "10", "/twenty": "20",
                      "/cent": "149109234501231.01", "/whole": "149109234501231.00"}
            sku = "A" if path == "/duplicate" or path in prices else path[1:].upper()
            price = "9007199254740993" if path == "/integer" else prices.get(path, "29")
            title = "Out" if path == "/drop" else "Field Notes"
            text = f'<article data-sku="{sku}"><h1>{title}</h1><div itemprop="price">{price}</div></article>'
            if path == "/cent":
                text = '<article data-sku="First"><h1>Field Notes</h1><div itemprop="price">0.1</div></article>' + text
            if path == "/a":
                text += '<a href="/blocked">No</a><a href="/drop">Skip</a>'
            if path == "/custom":
                text = text.replace("</article>", '<img src="./photo.jpg"></article>')
                text += ('<a class="page" href="/wrong" data-url="/chosen">Next</a>'
                         '<a class="page" href="/fallback">Missing</a>'
                         '<a data-url="/ignored">Other</a>')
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
    invalid_seed = dict(seed, follow=".page", follow_attr="bad name")
    request = json.dumps(dict(id=5, seed=invalid_seed)).encode() + b"\n"
    result = subprocess.run([exe, "worker"], env=env, input=request, capture_output=True,
                            check=True, timeout=5)
    rejected = json.loads(result.stdout)
    assert rejected["id"] == 5 and rejected["error"] and rejected["summary"]["pages"] == 0
    assert server.counts["/safe"] == 2
    for invalid in (b"\xff\n", b" " * 131073 + b"\n", wire[:15],
                    b'{"id":1,"id":2}\n', b'{"id":1,"sessions":[]}\n'):
        result = subprocess.run([exe, "worker"], env=env, input=invalid,
                                capture_output=True, timeout=5)
        assert result.returncode == 2 and not result.stdout, result
    return frames[:2]


async def cancellation_boundaries():
    # Suspend delivery of the handle after the OS has launched a real child.
    # A second cancellation while reaping must not detach the cleanup task.
    create = asyncio.create_subprocess_exec
    for persistent in (False, True):
        started, deliver = asyncio.Event(), asyncio.Event()
        waiting, finish = asyncio.Event(), asyncio.Event()
        children = []

        async def delayed(*args, **kwargs):
            child = await create(*args, **kwargs)
            children.append(child)
            wait = child.wait

            async def gated_wait():
                waiting.set()
                await finish.wait()
                return await wait()

            child.wait = gated_wait
            started.set()
            await deliver.wait()
            return child

        with patch("pipeline.worker.asyncio.create_subprocess_exec", delayed):
            task = asyncio.create_task(spawn(sys.executable, "-c", "import time; time.sleep(15)",
                                             persistent=persistent))
            try:
                async with asyncio.timeout(5):
                    await started.wait()
                    task.cancel()
                    deliver.set()
                    await waiting.wait()
                    task.cancel()
                    await asyncio.sleep(0)
                    assert not task.done()
                    finish.set()
                    await asyncio.gather(task, return_exceptions=True)
                    assert task.cancelled() and children[0].returncode is not None
            finally:
                deliver.set()
                finish.set()
                for child in children:
                    if child.returncode is None:
                        child.kill()
                    await child.wait()


def terminated_workers(exe, env, plan, directory):
    # The first robots request on each origin hangs while we terminate only
    # the Python parent. The client must close it before a replacement runs.
    base = [sys.executable, "-m", "pipeline"]
    db = Path(directory, "terminated.db")
    path = Path(directory, "terminated.json")
    worker = [*base, "work", "--workers", "1", "--spider", exe]
    with fixture(None) as left, fixture(None) as right, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as host:
        for site in (left, right):
            site.blocked = threading.Event()
            site.disconnected = threading.Event()
        seeds = [{"url": left.url + "/left"}, {"url": right.url + "/right"}]
        path.write_text(json.dumps(dict(plan, seeds=seeds)))
        subprocess.run([*base, "init", db, path], cwd=ROOT, env=env, check=True, capture_output=True, timeout=5)
        queue = host.queue = Queue(db)
        host.authorization = "Bearer " + env["SPIDER_PIPELINE_TOKEN"]
        thread = threading.Thread(target=host.serve_forever, daemon=True)
        thread.start()
        workers = []
        try:
            for args in ([db], ["--persistent", "--coordinator", f"http://127.0.0.1:{host.server_port}"]):
                workers.append(subprocess.Popen([*worker, *args], cwd=ROOT, env=env))
            assert left.blocked.wait(5) and right.blocked.wait(5)
            for process in workers:
                process.terminate()
            for process in workers:
                assert process.wait(timeout=5) == 143
            assert left.disconnected.wait(1) and right.disconnected.wait(1)
            report = queue.status()
            assert report["leased"] == 2 and report["records"] == 0, report
            # Poll and claim as soon as the original leases expire.
            subprocess.run([*worker, db], cwd=ROOT, env=env, check=True, timeout=12)
            report = queue.status()
            assert report["attempts"] == 4 and report["records"] == report["done"] == 2, report
            assert left.counts == Counter({"/robots.txt": 2, "/left": 1}), left.counts
            assert right.counts == Counter({"/robots.txt": 2, "/right": 1}), right.counts
        finally:
            for process in workers:
                if process.poll() is None:
                    process.kill()
                process.wait()
            host.shutdown()
            thread.join()


async def stalled_leases(job):
    # Hold the coordinator's blocking call open even after its asyncio waiter
    # is cancelled. Both execution modes must reap a real, busy child first.
    children = {}
    release = threading.Event()

    async def launch(*args, persistent=False, **kwargs):
        assert persistent not in children
        child = await spawn(sys.executable, "-c", "import time; time.sleep(15)", persistent=persistent)
        children[persistent] = child
        return child

    async def check(persistent, *, stale=False):
        actions = []
        renewals = []

        def call(action, payload):
            actions.append(action)
            if action == "claim":
                if len(actions) > 1:
                    return {"failed": 0}
                if stale:
                    time.sleep(3.1)
                return job
            assert action == "renew", actions
            renewals.append(time.monotonic())
            if len(renewals) == 1:
                if persistent:
                    # Spend more than one heartbeat waiting for a lost reply.
                    time.sleep(1.25)
                raise ConnectionResetError
            if not persistent or len(renewals) > 2:
                release.wait(10)
            return {"accepted": True}

        slot = Slot(None, persistent, [])
        args = SimpleNamespace(timeout=12, idle_timeout=0)
        started = time.monotonic()
        async with asyncio.timeout(6):
            await run_worker(SimpleNamespace(call=call), slot, "", args)
        if stale:
            assert actions == ["claim", "claim"] and slot.request_id == 0
            return
        assert children[persistent].returncode is not None and slot.process is None
        assert actions == ["claim"] + ["renew"] * (3 if persistent else 2) + ["claim"], actions
        # Count from the original dispatch, even if the retry succeeds.
        # Allow scheduling slack for reaping and the final claim.
        last = renewals[0] if persistent else started
        elapsed = time.monotonic() - last
        assert elapsed < 3.5, (elapsed, renewals)
        if persistent:
            assert renewals[2] - renewals[0] < 2, renewals

    assert job["plan"]["lease_seconds"] == 3
    try:
        with patch("pipeline.worker.spawn", launch):
            await asyncio.gather(check(True), check(False), check(True, stale=True))
    finally:
        release.set()


async def middleware_failures(directory):
    url = "https://example.org/"
    schema = dict(rows="article", key="sku", fields=[dict(name="sku", css="b")])
    path = Path(directory, "middleware.json")
    path.write_text(json.dumps(dict(schema=schema, seeds=[dict(url=url)], max_attempts=2)))
    signature = middleware([])[0]

    class SyntheticSlot(Slot):
        async def run(self, job):
            stream = asyncio.StreamReader()
            for key in ("first", "second"):
                row = dict(source=url, key=key, ok=True, data=dict(sku=key),
                           checks=[dict(name="sku", value=key, status="ok")])
                stream.feed_data(json.dumps(row).encode() + b"\n")
            stream.feed_eof()
            return await read_records(stream, job, self.hooks)

    async def process(data, source, key):
        visited.append(key)
        if key == "second":
            raise fault("private middleware details")
        return data

    for fault in (TimeoutError, BrokenPipeError, ConnectionResetError):
        visited = []
        db = Path(directory, f"{fault.__name__}.db")
        initialize(db, path, signature)
        args = SimpleNamespace(timeout=5, idle_timeout=0)
        slot = SyntheticSlot(None, False, [process])
        assert await run_worker(Queue(db), slot, signature, args) == (1, 0)
        assert visited == ["first", "second"], visited
        queue = Queue(db)
        report = queue.status()
        assert report["attempts"] == report["failed"] == 1 and not report["records"], report
        assert report["errors"][0]["error"] == "middleware failed", report
        with queue.connection() as conn:
            assert not conn.execute("SELECT 1 FROM observations").fetchone()

    # The worker's own deadline can expire inside a hook. That cancellation
    # must still reach asyncio.timeout, and an external cancellation must
    # still reach the caller. Both exercise the same middleware boundary.
    entered = asyncio.Event()

    async def wait_for_cancellation(data, source, key):
        entered.set()
        await asyncio.Event().wait()

    database = Path(directory, "middleware_deadline.db")
    initialize(database, path, signature)
    job = Queue(database).call("claim", {"hooks": signature})
    slot = SyntheticSlot(None, False, [wait_for_cancellation])
    result = await run_timed(slot, job, 0)
    assert entered.is_set() and result == {"error": "seed timeout", "retry": True}, result
    entered.clear()
    task = asyncio.create_task(run_timed(slot, job, 5))
    await asyncio.wait_for(entered.wait(), 2)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    else:
        raise AssertionError("a cancelled hook must propagate cancellation")


async def interrupted_runs(exe, queue, frames):
    # A one-shot process can die during a write or exit successfully with
    # inconsistent output. Neither the provisional row nor the faulty one
    # should reach SQLite, and a new lease should still be available.
    row, summary = frames[0]["row"], frames[1]["summary"]
    wrong = dict(row, data=dict(row["data"], price=30))
    two = dict(summary, emitted=2)
    faults = [
        'import os, signal; os.write(1, b\'{"source":\'); os.kill(os.getpid(), signal.SIGTERM)',
        f'print({json.dumps(wrong)!r}); print({json.dumps(two)!r}, file=sys.stderr)',
        'print(\'{"seeds":\', file=sys.stderr)',
    ]
    hooks = middleware([])[0]
    slot = Slot(exe, False, [])

    async def call(action, payload):
        return queue.call(action, payload)

    async def replacement(*args, **kwargs):
        body = f"import sys; print({json.dumps(row)!r}); " + fault
        return await spawn(sys.executable, "-u", "-c", body)

    # Keep requeued seeds in backoff until all three first attempts finish.
    with patch("pipeline.store.time.time", return_value=10), patch("pipeline.worker.spawn", replacement):
        for fault in faults:
            job = queue.call("claim", {"hooks": hooks})
            await attempt(call, slot, job, 5)
            report = queue.status()
            assert report["queued"] == 3 and not report["records"], report
    args = SimpleNamespace(timeout=10, idle_timeout=0)
    assert await run_worker(queue, slot, hooks, args) == (0, 0)
    report = queue.status()
    assert report["done"] == report["records"] == 3 and report["attempts"] == 6, report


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
        dict(valid, data=dict(valid["data"], price=29.0)),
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
    await stalled_leases(job)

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


def lost_claims(db, run, worker, env):
    class LostClaim(Handler):
        def end_headers(self):
            if self.path == "/claim":
                self.server.claims += 1
                # Reopen SQLite after committing each claim. Drop the first
                # reply completely, then truncate the second after headers.
                self.server.queue = Queue(db)
                if self.server.claims == 1:
                    self.wfile = BytesIO()
            elif self.path == "/retry-claim":
                self.server.retries += 1
            super().end_headers()
            if self.path == "/claim" and self.server.claims == 2:
                self.wfile = BytesIO()

    with ThreadingHTTPServer(("127.0.0.1", 0), LostClaim) as server:
        server.queue = Queue(db)
        server.authorization = "Bearer " + env["SPIDER_PIPELINE_TOKEN"]
        server.claims = server.retries = 0
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            run(*worker, "--coordinator", f"http://127.0.0.1:{server.server_port}")
        finally:
            server.shutdown()
            thread.join()
        assert server.claims == 3 and server.retries == 2
    report = Queue(db).status()
    assert report["attempts"] == report["done"] == report["records"] == 2, report
    assert not report["failed"] and not report["duplicates"]
    with sqlite3.connect(db) as conn:
        # An empty poll should leave no receipt.
        assert conn.execute("SELECT count(*) FROM claim_receipts").fetchone() == (2,)


async def lost_renewals(directory, plan):
    path = Path(directory, "renewals.json")
    db = Path(directory, "renewals.db")
    signature = middleware([])[0]
    seeds = [dict(url=f"https://example.org/{i}") for i in range(4)]
    path.write_text(json.dumps(dict(plan, per_origin=2, max_attempts=1, seeds=seeds)))
    initialize(db, path, signature)
    loop = asyncio.get_running_loop()
    renewed = {seed: asyncio.Event() for seed in range(1, 5)}
    deliveries = {seed: [] for seed in renewed}

    class Disconnect(Remote):
        def __init__(self):
            pass  # This transport never opens a socket.

        def request(self, action, body):
            message = json.loads(body)
            if action != "renew":
                return Queue(db).call(action, message)
            seed = message["id"]
            deliveries[seed].append(body)
            first = len(deliveries[seed]) == 1
            if first and seed == 3:
                raise ConnectionResetError("lost before delivery")
            reply = Queue(db).call(action, message)
            assert reply["accepted"]
            if first and seed == 1:
                raise ConnectionResetError("lost after commit")
            if first and seed == 4:
                raise IncompleteRead(b"{", 16)
            loop.call_soon_threadsafe(renewed[seed].set)
            return reply

    class SyntheticSlot(Slot):
        async def run(self, job):
            await renewed[job["id"]].wait()
            record = dict(key=str(job["id"]), source=job["url"], data={})
            return dict(records=[record], filtered=0)

    args = SimpleNamespace(spider=Path(sys.executable), workers=2, persistent=True,
                           middleware=[], timeout=5, idle_timeout=0)
    with patch("pipeline.worker.Slot", SyntheticSlot):
        async with asyncio.timeout(6):
            assert await work(Disconnect(), args) == 0
    for seed, bodies in deliveries.items():
        assert len(bodies) == (1 if seed == 2 else 2) and len(set(bodies)) == 1
    report = Queue(db).status()
    assert report["attempts"] == report["done"] == report["records"] == 4, report

    slot = SyntheticSlot(None, False, [])
    renewed[1].clear()
    requests = []

    # Lose the lease between deliveries. A retry must not follow the seed
    # onto its replacement token, or publish the original worker's rows.
    db = Path(directory, "replaced.db")
    path.write_text(json.dumps(dict(plan, max_attempts=2, seeds=seeds[:1])))
    initialize(db, path, signature)
    queue = Queue(db)
    with patch("pipeline.store.time.time", return_value=10) as clock:
        job = queue.call("claim", {"hooks": signature})

        async def replace(action, message):
            assert action == "renew"
            requests.append(message.copy())
            reply = queue.call(action, message)
            if len(requests) == 1:
                assert reply["accepted"]
                clock.return_value += plan["lease_seconds"]
                assert not queue.call("renew", message)["accepted"]
                replacement = queue.call("claim", {"hooks": signature})
                assert replacement["id"] == job["id"] and replacement["token"] != job["token"]
                raise ConnectionResetError
            assert not reply["accepted"]
            return reply

        await attempt(replace, slot, job, 5, claimed_at=loop.time() - 1)
        assert requests == [dict(id=job["id"], token=job["token"])] * 2
        report = queue.status()
        assert report["leased"] == 1 and not report["records"], report

    async def lost(action, message):
        assert action == "renew"
        requests.append(message.copy())
        raise IncompleteRead(b"{", 16)

    requests.clear()
    try:
        await attempt(lost, slot, job, 5, claimed_at=loop.time() - 1)
        raise AssertionError("ignored two interrupted replies")
    except IncompleteRead:
        assert len(requests) == 2 and requests[0] == requests[1]

    # A transport error may arrive after the deadline before asyncio's
    # timeout callback gets a turn. Don't dispatch a replay in that gap.
    async def late(action, message):
        now.return_value += plan["lease_seconds"]
        await lost(action, message)

    requests.clear()
    with patch.object(loop, "time", return_value=loop.time()) as now:
        await attempt(late, slot, job, 5, claimed_at=loop.time() - 1)
    assert len(requests) == 1


async def failure_receipts(db):
    # Reopen SQLite for every delivery, including the repeated request.
    # The worker must keep draining after a lost failure acknowledgement.
    reports = {}
    visited = []
    signature = middleware([])[0]

    class Disconnect(Remote):
        def __init__(self):
            pass  # This transport never opens a socket.

        def request(self, action, body):
            message = json.loads(body)
            if action != "fail":
                return Queue(db).call(action, message)
            seed = message["id"]
            if seed in reports:
                assert body == reports[seed]
                reply = Queue(db).call(action, message)
                assert reply == {"accepted": True}
                return reply
            reports[seed] = body
            if seed == 3:
                raise ConnectionResetError("lost before delivery")
            assert Queue(db).call(action, message)["accepted"]
            if seed == 1:
                clock.return_value = 10.25  # A replay must not postpone the retry to 11.25.
                raise ConnectionResetError("lost after commit")
            raise IncompleteRead(b"{", 16)

    class SyntheticSlot(Slot):
        async def run(self, job):
            visited.append(job["id"])
            if job["id"] == 3:
                clock.return_value = 11  # First retry becomes eligible.
            if len(visited) == 4:
                assert visited == [1, 2, 3, 1]
                # A delayed copy can't end a replacement lease.
                assert Queue(db).call("fail", json.loads(reports[1]))["accepted"]
                return dict(records=[], filtered=1)
            return dict(error="no match" if job["id"] != 1 else "timeout", retry=job["id"] == 1)

    with patch("pipeline.store.time.time", return_value=10) as clock:
        args = SimpleNamespace(timeout=5, idle_timeout=0)
        async with asyncio.timeout(5):
            assert await run_worker(Disconnect(), SyntheticSlot(None, False, []), signature, args) == (2, 0)
    assert visited == [1, 2, 3, 1]
    queue = Queue(db)
    before = queue.status()
    assert before["attempts"] == 4 and before["done"] == before["filtered"] == 1
    assert before["failed"] == 2 and not before["leased"] and not before["queued"]
    for raw in reports.values():
        report = json.loads(raw)
        assert queue.call("fail", report)["accepted"]
        for changed in (dict(report, retry=not report["retry"]), dict(report, error="changed"),
                        dict(report, token="other"), dict(report, idempotent=False)):
            assert not queue.call("fail", changed)["accepted"]
        assert not queue.call("finish", report)["accepted"]
    assert queue.status() == before
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT count(*), max(length(digest)) FROM failure_receipts").fetchone() == (3, 32)
        assert conn.execute("SELECT count(*) FROM claim_receipts").fetchone() == (4,)


def completion_receipts(db):
    class LostReply(Handler):
        def end_headers(self):
            # At this point SQLite has already committed. Drop the first
            # response entirely and truncate the third after its headers.
            if self.path == "/finish":
                self.server.finishes += 1
                if self.server.finishes == 1:
                    self.wfile = BytesIO()
            super().end_headers()
            if self.path == "/finish" and self.server.finishes == 3:
                self.wfile = BytesIO()

    hooks = {"hooks": middleware([])[0]}
    # Reopen a queue with a live lease from before receipts were available.
    queue = Queue(db)
    first = queue.call("claim", hooks)
    with sqlite3.connect(db) as conn:
        conn.execute("DROP TABLE IF EXISTS completion_receipts")
    with patch.dict(os.environ, SPIDER_PIPELINE_TOKEN=secrets.token_hex(32)), \
            ThreadingHTTPServer(("127.0.0.1", 0), LostReply) as server:
        server.queue = Queue(db)
        server.authorization = authorization()
        server.finishes = 0
        remote = Remote(f"http://127.0.0.1:{server.server_port}")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            row = dict(key="A", source=first["url"], data={"price": 10})
            payload = dict(id=first["id"], token=first["token"], records=[row], filtered=1)
            assert remote.call("finish", payload)["accepted"] and server.finishes == 2
            second = remote.call("claim", hooks)
            dropped = dict(id=second["id"], token=second["token"], records=[], filtered=2)
            assert remote.call("finish", dropped)["accepted"] and server.finishes == 4
        finally:
            server.shutdown()
            thread.join()

    queue = Queue(db)
    before = queue.status()
    assert before["attempts"] == before["done"] == 2 and before["filtered"] == 3
    assert before["records"] == 1 and not before["duplicates"]
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM seeds WHERE token IS NOT NULL").fetchone() == (0,)
        assert conn.execute("SELECT length(digest) FROM completion_receipts").fetchall() == [(32,), (32,)]
        expiry = conn.execute("SELECT max(deadline) FROM seeds").fetchone()[0]
    with patch("pipeline.store.time.time", return_value=expiry + 1):
        message = dict(payload, idempotent=True)
        assert queue.call("finish", message)["accepted"]
        assert queue.call("finish", dict(dropped, idempotent=True))["accepted"]
        for changed in (payload, dict(message, filtered=0), dict(message, id=second["id"]),
                        dict(message, token=second["token"]),
                        dict(message, records=[dict(row, data={"price": 10.0})])):
            assert not queue.call("finish", changed)["accepted"]
        assert not queue.call("renew", message)["accepted"]
        assert not queue.call("fail", message)["accepted"]
        assert queue.status() == before


def transactions(db, url, run):
    queue = Queue(db)
    params = {"hooks": middleware([])[0]}
    first = queue.call("claim", params)
    initial = dict(key="A", source=url + "/a", data={"list": [1, None], "price": 10})
    same = dict(initial, source=url + "/b", data={"price": 10, "list": [1, None]})
    other = dict(initial, data={"list": [True, None], "price": 10})
    assert queue.call("finish", first | dict(records=[initial], filtered=0))["accepted"]
    second = queue.call("claim", params)
    before = queue.status()
    assert before["records"] == 1 and before["leased"] == 1
    # The last row is invalid. Roll back the provisional conflict, repeats
    # and new key, and keep the lease available for a valid submission.
    invalid = [other, same, dict(same, key="B"), dict(same, source="https://wrong.example/")]
    try:
        queue.call("finish", second | dict(records=invalid, filtered=3))
        raise AssertionError("accepted a different origin")
    except ValueError:
        assert queue.status() == before and json.loads(run("export", db)) == initial
    records = [same, other, other, dict(other, data={"list": [None, 1], "price": 10})]
    assert queue.call("finish", second | dict(records=records, filtered=3))["accepted"]
    assert not queue.call("finish", second | dict(records=records, filtered=3))["accepted"]
    status = queue.status()
    assert status["duplicates"] == 2 and status["conflicts"] == 1 and status["records"] == 0
    assert status["filtered"] == 3 and status["done"] == 2
    assert not run("export", db, code=1)
    review = [json.loads(line) for line in run("conflicts", db, code=1).splitlines()]
    assert len(review) == 4 and sum(row["occurrences"] for row in review) == 5
    assert dict(other, occurrences=2) in review

    # Reject a completion with zero native matches. The same lease can still
    # report that middleware dropped every verified row.
    third = queue.call("claim", params)
    before = queue.status()
    try:
        queue.call("finish", third | dict(records=[], filtered=0))
        raise AssertionError("accepted completion without a native match")
    except ValueError:
        assert queue.status() == before
    assert queue.call("finish", third | dict(records=[], filtered=1))["accepted"]
    assert queue.status() == dict(before, leased=0, done=3, filtered=4)


def atomic_exports(db, run):
    queue = Queue(db)
    job = queue.call("claim", {"hooks": middleware([])[0]})
    rows = [dict(key=k, source=job["url"], data={"title": "café"}) for k in "AB"]
    assert queue.call("finish", job | dict(records=rows, filtered=0))["accepted"]
    expected = run("export", db).encode()
    output = db.with_name("products.jsonl")
    previous = b'{"key":"previous"}\n'
    output.write_bytes(previous)
    # The first row has been written by the time the damaged second row
    # aborts the export. Preserve the previous publication across a restart.
    with queue.connection() as conn:
        conn.execute("UPDATE observations SET data='bad' WHERE key='B'")
    assert not run("export", db, "--output", output, code=2)
    assert output.read_bytes() == previous and not list(db.parent.glob(".pipeline-*"))
    with queue.connection() as conn:
        conn.execute("UPDATE observations SET data=(SELECT data FROM observations WHERE key='A') WHERE key='B'")
    assert not run("export", db, "--output", output)
    assert output.read_bytes() == expected
    if os.name == "posix":
        assert output.stat().st_mode & 0o077 == 0
    for suffix in ("", "-shm", "-wal", "-journal"):
        run("export", db, "--output", str(db) + suffix, code=2)

    # Both commands still publish a complete snapshot when they exit 1.
    second = queue.call("claim", {"hooks": middleware([])[0]})
    changed = dict(rows[0], source=second["url"], data={"title": "new"})
    assert queue.call("finish", second | dict(records=[changed], filtered=0))["accepted"]
    for action in ("export", "conflicts"):
        assert not run(action, db, "--output", output, code=1)
        assert output.read_bytes() == run(action, db, code=1).encode()


def decimal_prices(directory, plan, path, origin, exe, run):
    # Both prices round to the same float. No part of the affected seed
    # should commit, including the valid first row of the /cent page.
    seeds = [dict(url=origin + suffix) for suffix in ("/cent", "/whole", "/integer")]
    path.write_text(json.dumps(dict(plan, seeds=seeds)))
    for mode in ([], ["--persistent"]):
        db = Path(directory, f"prices-{len(mode)}.db")
        run("init", db, path)
        work = ("work", db, "--spider", exe, "--workers", "1", *mode)
        run(*work, code=1)
        status = json.loads(run("status", db))
        assert status["failed"] == 1 and status["attempts"] == 3 and status["done"] == 2
        assert status["records"] == 2 and not status["duplicates"] and not status["conflicts"]
        assert "lose precision" in status["errors"][0]["error"] and "text field" in status["errors"][0]["error"]
        run(*work, code=1)
        assert json.loads(run("status", db)) == status
        rows = [json.loads(line) for line in run("export", db).splitlines()]
        assert [r["key"] for r in rows] == ["A", "INTEGER"]
        assert rows[0]["source"] == origin + "/whole"
        assert type(rows[0]["data"]["price"]) is float and rows[0]["data"]["price"] == 149109234501231.0
        assert type(rows[1]["data"]["price"]) is int and rows[1]["data"]["price"] == 9007199254740993

    # Reject ambiguous values on disk too. A reopened queue must never
    # silently re-encode a damaged observation or a lossy keep condition.
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE observations SET data=? WHERE key='A'", ('{"price":149109234501231.01}',))
    assert not run("export", db, code=2)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE observations SET data=? WHERE key='A'", ('{"price":29,"price":30}',))
        settings = conn.execute("SELECT plan FROM settings").fetchone()[0]
    assert not run("export", db, code=2)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE settings SET plan=?", (settings.replace('"Field Notes"', '149109234501231.01'),))
    run("status", db, code=2)

    # A text field preserves both spellings and reports a real conflict.
    fields = [dict(f, type="text") if f["name"] == "price" else f for f in plan["schema"]["fields"]]
    schema = dict(plan["schema"], fields=fields)
    db = Path(directory, "text-prices.db")
    path.write_text(json.dumps(dict(plan, seeds=seeds[:2], schema=schema)))
    run("init", db, path)
    run("work", db, "--persistent", "--spider", exe, "--workers", "1", code=1)
    status = json.loads(run("status", db))
    assert status["conflicts"] == 1 and status["done"] == 2 and not status["failed"] and not status["duplicates"]
    assert json.loads(run("export", db, code=1))["key"] == "First"
    review = [json.loads(line) for line in run("conflicts", db, code=1).splitlines()]
    assert [r["data"]["price"] for r in review] == ["149109234501231.00", "149109234501231.01"]


def finish_order(directory, plan, path, origin, run):
    # Claim all four leases before committing any, then reverse the order.
    # A low-priority source sorts first and the two preferred URLs tie.
    seeds = [dict(url=origin + suffix, priority=priority) for suffix, priority in
             [("/a", 0), ("/c", 9), ("/b", 9), ("/d", 0)]]
    path.write_text(json.dumps(dict(plan, seeds=seeds, per_origin=4)))
    outputs = []
    for reverse in (False, True):
        db = Path(directory, f"order-{reverse}.db")
        run("init", db, path)
        queue = Queue(db)
        jobs = [queue.call("claim", {"hooks": middleware([])[0]}) for _ in seeds]
        for job in reversed(jobs) if reverse else jobs:
            stable = dict(key="A", source=job["url"], data={"price": 10})
            price = 20 if job["url"].endswith("/d") else 10
            disputed = dict(stable, key="B", data={"price": price})
            assert queue.call("finish", job | dict(records=[stable, disputed], filtered=0))["accepted"]
        exported = run("export", db, code=1)
        assert json.loads(exported)["source"] == origin + "/b"
        assert queue.status()["duplicates"] == 5
        outputs.append((queue.status(), exported, run("conflicts", db, code=1)))
    assert outputs[0] == outputs[1]


def legacy_queue(db, plan, origin, run):
    # Build an unversioned queue with one surviving row, one lost repeat,
    # one pending seed and a malformed old record.
    params = {"hooks": middleware([])[0]}
    old = dict(key="A", source=origin + "/ten", data={"price": 10})
    with sqlite3.connect(db) as conn:
        conn.executescript(DDL + "CREATE TABLE records(key TEXT PRIMARY KEY, record TEXT NOT NULL);")
        conn.execute("INSERT INTO settings VALUES (?,?)",
                     (json.dumps({k: v for k, v in plan.items() if k != "seeds"}), params["hooks"]))
        conn.execute("""INSERT INTO seeds(url, origin, priority, state, attempts, duplicates)
                        VALUES (?,?,0,'done',1,1),(?,?,0,'queued',0,0)""",
                     (old["source"], origin, origin + "/twenty", origin))
        conn.execute("INSERT INTO records VALUES ('A', ?), ('B', 'invalid')", (json.dumps(old),))
    run("status", db, code=2)
    with sqlite3.connect(db) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM records").fetchone() == (2,)
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='observations'").fetchone()
        conn.execute("DELETE FROM records WHERE key='B'")
    assert json.loads(run("export", db)) == old
    queue = Queue(db)
    report = queue.status()
    assert report["legacy_duplicates"] == 1 and not report["duplicates"] and not report["conflicts"]
    assert report["done"] == report["queued"] == report["records"] == 1
    job = queue.call("claim", params)
    new = dict(old, source=job["url"], data={"price": 20})
    assert queue.call("finish", job | dict(records=[new], filtered=0))["accepted"]
    assert not run("export", db, code=1)
    assert [json.loads(line) for line in run("conflicts", db, code=1).splitlines()] == [
        dict(old, occurrences=1), dict(new, occurrences=1)]
    with sqlite3.connect(db) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        conn.execute("PRAGMA user_version=99")
    run("status", db, code=2)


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

        asyncio.run(cancellation_boundaries())
        asyncio.run(middleware_failures(directory))
        asyncio.run(lost_renewals(directory, plan))
        if os.name == "posix":
            terminated_workers(exe, env, plan, directory)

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
        crawl = plan["crawl"]
        for invalid in [dict(follow_attr="data-url"), dict(follow=" ", follow_attr="data-url"),
                        *(dict(follow=".page", follow_attr=name)
                          for name in ("", "bad name", "1href", "x" * 129, 1))]:
            plan["crawl"] = dict(crawl, **invalid)
            init(left.url + "/custom", code=2)
            assert not db.exists()
        plan["crawl"] = crawl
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

        assert report["conflicts"] == 0 and not run("conflicts", db)

        # Reverse the seed order between a local persistent worker and a
        # remote one-shot worker. Both must publish byte-identical results.
        urls = [left.url + suffix for suffix in ("/ten", "/twenty", "/also-ten", "/clean")]
        db = Path(directory, "local.db")
        init(*urls)
        run(*worker, db, code=1)
        local = status(), run("export", db, code=1), run("conflicts", db, code=1)
        counts, safe, review = local
        assert counts["done"] == 4 and counts["failed"] == 0
        assert counts["records"] == counts["conflicts"] == counts["duplicates"] == 1
        assert json.loads(safe)["key"] == "CLEAN"
        entries = [json.loads(line) for line in review.splitlines()]
        assert [(r["source"], r["data"]["price"]) for r in entries] == [
            (urls[2], 10), (urls[0], 10), (urls[1], 20)]
        assert all(r["key"] == "A" and r["occurrences"] == 1 for r in entries)
        db = Path(directory, "remote.db")
        init(*reversed(urls))
        coordinator = subprocess.Popen([*base, "serve", db, "--port", "0"], stdout=subprocess.PIPE,
                                       text=True, env=env, cwd=ROOT)
        try:
            url = coordinator.stdout.readline().strip()
            run("work", "--coordinator", url, "--workers", "1", "--spider", exe, code=1)
        finally:
            coordinator.terminate()
            coordinator.wait(timeout=5)
            coordinator.stdout.close()
        run(*worker, db, code=1)
        assert local == (status(), run("export", db, code=1), run("conflicts", db, code=1))

        # One-shot and persistent workers must honor the same attribute.
        # Missing data-url never falls back to href.
        plan["crawl"] = dict(crawl, follow=".page", follow_attr="data-url")
        plan["schema"]["fields"].append({
            "name": "photo", "css": "img::attr(src)", "type": "absolute_url", "required": False,
        })
        for mode in ([], ["--persistent"]):
            db = Path(directory, "custom-persistent.db" if mode else "custom.db")
            before = left.counts.copy()
            init(left.url + "/custom")
            run("work", db, "--spider", exe, "--workers", "1", *mode)
            records = [json.loads(line) for line in run("export", db).splitlines()]
            assert [r["key"] for r in records] == ["CHOSEN", "CUSTOM"], records
            assert records[0]["data"]["photo"] is None
            assert records[1]["data"]["photo"] == left.url + "/photo.jpg"
            assert left.counts - before == Counter({"/robots.txt": 1, "/custom": 1, "/chosen": 1})
        plan["schema"]["fields"].pop()
        plan["crawl"] = crawl

        db = Path(directory, "claims.db")
        path.write_text(json.dumps(dict(plan, max_attempts=1, per_origin=2, seeds=[
            dict(url=left.url + "/claim1"), dict(url=left.url + "/claim2")])))
        run("init", db, path)
        lost_claims(db, run, worker, env)
        assert left.counts["/claim1"] == left.counts["/claim2"] == 1
        db = Path(directory, "transactions.db")
        init(left.url + "/a", left.url + "/b", left.url + "/drop")
        transactions(db, left.url, run)
        db = Path(directory, "exports.db")
        init(left.url + "/a", left.url + "/b")
        atomic_exports(db, run)
        db = Path(directory, "receipts.db")
        init(left.url + "/a", left.url + "/drop")
        completion_receipts(db)
        db = Path(directory, "failure-receipts.db")
        init(left.url + "/transient", left.url + "/terminal", left.url + "/disconnect")
        asyncio.run(failure_receipts(db))
        decimal_prices(directory, plan, path, left.url, exe, run)
        finish_order(directory, plan, path, left.url, run)
        legacy_queue(Path(directory, "old.db"), plan, left.url, run)

        frames = protocol(exe, env, plan, left)
        db = Path(directory, "interrupted-runs.db")
        init(*(left.url + path for path in ("/first", "/second", "/third")))
        asyncio.run(interrupted_runs(exe, Queue(db), frames))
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
        # Leave time for both enqueue processes to import their modules on
        # a busy runner. Check the intervening state without spawning a CLI.
        with subprocess.Popen([*base, *worker, db, "--idle-timeout", "5"], cwd=ROOT, env=env) as live:
            deadline = time.monotonic() + 10
            while Queue(db).status()["done"] != 1:
                assert time.monotonic() < deadline and live.poll() is None
                time.sleep(0.05)
            path.write_text(json.dumps([dict(url=left.url + "/late"), dict(url="file:///etc/hosts")]))
            run("enqueue", db, path, code=2)
            assert Queue(db).status()["queued"] == 0
            path.write_text(json.dumps([dict(url=left.url + "/initial", priority=20),
                                        dict(url=left.url + "/late"),
                                        dict(url=left.url + "/late#anchor", priority=5)]))
            run("enqueue", db, path)
            assert live.wait(timeout=20) == 0
        final = status()
        assert final["done"] == final["attempts"] == 2 and left.counts["/initial"] == 1, (final, left.counts)
        assert left.counts["/late"] == 1
        with sqlite3.connect(db) as conn:
            assert conn.execute("SELECT priority FROM seeds ORDER BY id").fetchall() == [(0,), (5,)]

        db = Path(directory, "leases.db")
        init(left.url + "/fresh", left.url + "/next")
        queue = Queue(db)
        params = {"hooks": middleware([])[0]}
        with patch("pipeline.store.time.time") as clock:
            clock.return_value = 10
            request = dict(params, request_id=secrets.token_hex(16))
            old = queue.call("claim", request)
            assert queue.call("claim", params) == {"wait": True}
            clock.return_value = 12
            assert queue.call("renew", old)["accepted"]
            clock.return_value = 14
            queue = Queue(db)
            assert queue.call("retry-claim", request) == old
            assert queue.call("claim", params) == {"wait": True}
            for invalid in (dict(request, hooks="different"), dict(request, request_id="")):
                try:
                    queue.call("retry-claim", invalid)
                    raise AssertionError("accepted invalid claim retry")
                except ValueError:
                    pass
            record = dict(key="ok", source=old["url"], data={})
            late = old | dict(records=[record], filtered=0, idempotent=True)
            # The transaction reaches the deadline after observing a row.
            # A subsequent delivery must find neither the row nor a receipt.
            clock.side_effect = [14, 15]
            assert not queue.call("finish", late)["accepted"]
            clock.side_effect = None
            clock.return_value = 15
            assert not queue.call("finish", late)["accepted"]
            with queue.connection() as conn:
                assert not conn.execute("SELECT 1 FROM completion_receipts").fetchone()
                assert not conn.execute("SELECT 1 FROM observations").fetchone()
            clock.return_value = 16
            # Neither delivery may extend the lease or recover a newer token.
            assert queue.call("retry-claim", request) == {"wait": True}
            # A retry can arrive before the first copy.
            replacement = dict(params, request_id=secrets.token_hex(16))
            new = queue.call("retry-claim", replacement)
            assert queue.call("claim", replacement) == new
            assert old["id"] == new["id"] and old["token"] != new["token"]
            assert queue.call("claim", request) == {"wait": True}
            assert not queue.call("finish", late)["accepted"]
            try:
                queue.call("finish", new | dict(records=[record, dict(record, key="")], filtered=0))
                raise AssertionError("accepted a malformed batch")
            except ValueError:
                assert queue.status()["records"] == 0
            clock.return_value = 20
            assert queue.status()["failed"] == 1
            assert queue.call("retry-claim", request) == {"wait": True}
            last = queue.call("claim", params)
            # A legacy worker does not request receipts. Never invent one on a later replay.
            failure = last | dict(error="timeout", retry=True)
            assert queue.call("fail", failure)["accepted"]
            assert not queue.call("fail", dict(failure, idempotent=True))["accepted"]
            assert queue.call("claim", params) == {"wait": True}
        run("work", db, "--spider", exe, code=1)
        assert status()["attempts"] == 4 and status()["records"] == 1
        with sqlite3.connect(db) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        print("pipeline checks passed (persistent and one-shot workers, coordinator, conflicts, migration, enqueue, leases, restarts)")


if __name__ == "__main__":
    main(sys.argv[1])
