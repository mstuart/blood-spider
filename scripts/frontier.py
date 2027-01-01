"""Exercise a real on-disk queue with local HTTP and process boundaries."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import select
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

binary = Path(sys.argv[1]).resolve(strict=True)
seen = Counter()
local_env = {**os.environ, "NO_PROXY": "*", "no_proxy": "*"}
started = threading.Event()
released = threading.Event()


class Site(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        seen[self.path] += 1
        status = 200
        body = "<title>Page " + self.path + "</title>"
        if self.path == "/robots.txt":
            body = "User-agent: *\nDisallow: /private\n"
            if getattr(self.server, "delayed", False):
                self.server.robots_at.append(time.time_ns() // 1_000_000)
                body += "Crawl-delay: 1.5\n"
        elif self.path in ("/a","/b"):
            body += ('<a href="/shared#now">Shared</a><a href="/private">Private</a>'
                     '<a href="https://example.invalid/">Other</a><a href="/child">More</a>')
        elif self.path == "/child":
            body += '<a href="/deep">Not followed</a>'
        elif self.path == "/missing":
            status = 404
        elif self.path in ("/redirect-a", "/redirect-b", "/redirect-new", "/redirect-forbidden"):
            status = 302
        elif self.path == "/partial":
            status = 206
        elif self.path in ("/slow", "/other") and not released.is_set():
            # The parent kills this worker while the request is in flight.
            self.close_connection = True
            started.set()
            released.wait(timeout=10)
            return
        data = body.encode()
        self.send_response(status)
        if status == 302:
            target = {"/redirect-new": "/target-new", "/redirect-forbidden": "/private"}
            self.send_header("Location", target.get(self.path, "/target"))
        self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def invoke(action,*flags,data="",code=0,folder=None):
    proc = subprocess.run([binary,"frontier",action,folder or queue,*flags],input=data,text=True,
                          timeout=30, capture_output=True, check=False,
                          env=local_env)
    assert proc.returncode == code, (action, proc.returncode, proc.stderr, proc.stdout[:300])
    return proc.stdout


def call(action,*flags,**kwargs):
    return json.loads(invoke(action,*flags,**kwargs))


def lease_jobs(count):
    return call("claim","--jobs",str(count))


def run_claim(claim):
    return call("execute","--delay-ms","0",data=json.dumps(claim),folder="-")


def checked_status(folder, *, legacy=False):
    """Cross-check a quiescent queue against its individual tasks and tickets."""
    snapshot = call("status", folder=folder)
    with closing(sqlite3.connect((folder / "frontier.db").as_uri() + "?mode=ro", uri=True)) as db:
        counts = dict(db.execute("SELECT state,count(*) FROM queue GROUP BY state"))
        assert counts.keys() <= {0, 1, 2}, counts
        pending, succeeded, failed = (counts.get(i, 0) for i in range(3))
        leased, = db.execute("""
            SELECT count(*) FROM queue q JOIN origins o USING(origin)
            WHERE q.state=0 AND q.ticket>0 AND q.ticket=o.ticket AND o.active>0 AND o.due>?
        """, (time.time_ns() // 1_000_000,)).fetchone()
        if legacy:
            assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='frontier_counts'").fetchall()
        else:
            rows = db.execute("SELECT id,pending,succeeded,failed FROM frontier_counts").fetchall()
            assert rows == [(1, pending, succeeded, failed)], (rows, counts)
    expected = dict(pending=pending, succeeded=succeeded, failed=failed, leased=leased)
    assert snapshot == expected, (snapshot, expected)
    return snapshot


def upgrade(folder, action):
    # Recreate the 0.12 schema without requiring a second binary in CI.
    folder.mkdir(mode=0o700)
    origin = "https://old.invalid"
    expires = time.time_ns() // 1_000_000 + 600_000
    with closing(sqlite3.connect(folder / "frontier.db")) as db, db:
        db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE origins(origin TEXT PRIMARY KEY, ready INTEGER DEFAULT 1,
                due INTEGER DEFAULT 0, ticket INTEGER DEFAULT 0, active INTEGER DEFAULT 0,
                width INTEGER DEFAULT 1);
            CREATE INDEX schedule ON origins(ready,due,origin);
            CREATE TABLE queue(id INTEGER PRIMARY KEY, url TEXT NOT NULL UNIQUE, origin TEXT NOT NULL,
                remaining INTEGER NOT NULL, hops INTEGER DEFAULT 0, state INTEGER DEFAULT 0,
                ticket INTEGER DEFAULT 0, result TEXT);
            CREATE INDEX pending ON queue(origin,state,id);
        """)
        db.execute("INSERT INTO origins(origin,due,ticket,active) VALUES(?,?,2,1)", (origin, expires))
        for i, state in enumerate((1, 2, 0), start=1):
            url = f"{origin}/{i}"
            result = dict(id=i, url=url, status=200 if state == 1 else 404,
                          error="" if state == 1 else "Status", redirect="", values=[], links=[])
            db.execute("INSERT INTO queue(url,origin,remaining,state,ticket,result) VALUES(?,?,0,?,?,?)",
                       (url, origin, state, 1 if state else 2, json.dumps(result) if state else None))
    before = invoke("export", folder=folder)
    assert len(before.splitlines()) == 2
    initial = dict(pending=1, succeeded=1, failed=1, leased=1)
    assert checked_status(folder, legacy=True) == initial
    if action == "enqueue":
        invoke("enqueue", folder=folder, data=f"{origin}/1#repeat\n{origin}/4\n")
        expected = dict(pending=2, succeeded=1, failed=1, leased=1)
    elif action == "claim":
        assert call("claim", folder=folder) is None
        expected = initial
    else:
        item = dict(id=3, url=origin + "/3", remaining=0, hops=0)
        lease = dict(origin=origin, ticket=2, expires=expires, items=[item])
        page = dict(id=3, url=item["url"], status=200)
        reply = dict(lease=lease, elapsed_ms=1, delay_ms=0, pages=[page])
        # A failed first completion must also roll back schema and lease changes.
        bad_reply = dict(reply, pages=[dict(page, id=4)])
        invoke("complete", folder=folder, data=json.dumps(bad_reply), code=2)
        assert checked_status(folder, legacy=True) == initial
        invoke("complete", folder=folder, data=json.dumps(reply))
        expected = dict(pending=0, succeeded=2, failed=1, leased=0)
    assert checked_status(folder) == expected
    assert invoke("export", folder=folder).startswith(before)


def reply_limits(folder):
    origin = "https://limit.invalid"
    invoke("enqueue", "--depth", "1", folder=folder, data=f"{origin}/a\n{origin}/b\n")
    lease = call("claim", folder=folder)
    first = dict(id=1, url=origin + "/a", status=200, links=[origin + "/child"])
    page = dict(id=2, url=origin + "/b", status=200, error="", redirect="", values=[],
                links=[f"{origin}/p/{i}/" for i in range(1000)])
    reply = dict(lease=lease, elapsed_ms=1, delay_ms=0, pages=[first, page])

    def reject():
        # The first page inserts a child before the malformed second page rolls back the batch.
        invoke("complete", folder=folder, data=json.dumps(reply), code=2)
        assert checked_status(folder) == dict(pending=2, leased=2, succeeded=0, failed=0)
        assert not invoke("export", folder=folder)

    # Validate the original spelling of worker URLs, even when normalization
    # would turn the URL into a child already inserted earlier in the batch.
    target = origin + "/untrusted/../child"
    for change in (dict(links=[target]), dict(status=302, links=[], redirect=target)):
        reply["pages"][1] = dict(page, **change)
        reject()
    reply["pages"][1] = page
    reject()
    # Match the worker's compact ASCII representation including all default fields.
    links = page["links"]
    links.pop()
    size = len(json.dumps(page, separators=(",", ":")))
    padding, extra = divmod(2 * 1024 * 1024 - size, len(links))
    for i in range(len(links)):
        links[i] += "x" * (padding + (i < extra))
    links[-1] += "x"
    reject()
    links[-1] = links[-1][:-1]
    invoke("complete", folder=folder, data=json.dumps(reply))
    assert checked_status(folder) == dict(pending=1000, leased=0, succeeded=2, failed=0)


def contention(folder):
    # All origins are distinct, so no successful claim can block another one.
    urls = [f"https://site-{i}.invalid/test" for i in range(24)]
    def submit(url):
        invoke("enqueue", folder=folder, data=url+"\n"+url+"#fragment\n")

    with ThreadPoolExecutor(max_workers=len(urls)) as pool:
        list(pool.map(submit, urls))
    assert call("status", folder=folder)["pending"] == len(urls)

    def together(operation, items, reader="status"):
        workers = len(items) + 8
        barrier = threading.Barrier(workers, timeout=10)

        def run(i):
            barrier.wait()
            if i < len(items):
                return operation(items[i])
            if reader == "export":
                return invoke("export", folder=folder)
            return call("status", folder=folder)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            replies = list(pool.map(run, range(workers)))
        return replies[:len(items)], replies[len(items):]

    def claim(_):
        return call("claim", "--jobs", "1", folder=folder)

    def complete(lease):
        item, = lease["items"]
        page = {"id": item["id"], "url": item["url"], "status": 200, "values": [item["url"]]}
        result = {"lease": lease, "elapsed_ms": 1, "delay_ms": 0, "pages": [page]}
        invoke("complete", folder=folder, data=json.dumps(result))

    leases, snapshots = together(claim, urls)
    assert all(leases), leases
    assert {lease["items"][0]["url"] for lease in leases} == set(urls)
    for snapshot in snapshots:
        assert snapshot["pending"] == len(urls) and 0 <= snapshot["leased"] <= len(urls), snapshot
        assert snapshot["succeeded"] == snapshot["failed"] == 0, snapshot
    assert call("status", folder=folder)["leased"] == len(urls)
    _, snapshots = together(complete, leases)
    for snapshot in snapshots:
        assert snapshot["pending"] == snapshot["leased"] and snapshot["failed"] == 0, snapshot
        assert snapshot["pending"] + snapshot["succeeded"] == len(urls), snapshot
    assert checked_status(folder) == {
        "pending": 0, "leased": 0, "succeeded": len(urls), "failed": 0,
    }
    # A short export can close the last WAL reader just as the next process opens.
    expected = invoke("export", folder=folder)
    for _ in range(4):
        empty, exports = together(claim, range(8), reader="export")
        assert all(lease is None for lease in empty)
        assert all(snapshot == expected for snapshot in exports)
    duplicates = "".join(url + "#again\n" for url in urls)
    assert call("enqueue", folder=folder, data=duplicates) == {"submitted": len(urls)}
    # Inspect before an empty claim can silently repair spuriously ready origins.
    with closing(sqlite3.connect(folder / "frontier.db")) as db:
        assert db.execute("SELECT count(*) FROM origins WHERE ready=1").fetchone() == (0,)
    assert claim(None) is None
    invoke("enqueue", folder=folder, data=duplicates + urls[0] + "/new\n")
    assert claim(None)["items"][0]["url"] == urls[0] + "/new"
    assert checked_status(folder) == dict(pending=1, leased=1, succeeded=len(urls), failed=0)
    assert call("work", folder=folder) == dict(processed=0, failed=0)
    rows = [json.loads(line) for line in invoke("export", folder=folder).splitlines()]
    assert sorted(row["values"] for row in rows) == sorted([url] for url in urls), rows
    assert [row["id"] for row in rows] == list(range(1, len(urls)+1))


def change_feed(folder):
    a, b = "https://a.invalid", "https://b.invalid"
    invoke("enqueue", folder=folder, data=f"{a}/1\n{b}/2\n{a}/3\n")

    def read(after=0, limit=100):
        data = invoke("changes", "--after", str(after), "--limit", str(limit), folder=folder)
        return [json.loads(line) for line in data.splitlines()]

    def reply(lease):
        pages = [dict(id=i["id"], url=i["url"], status=200) for i in lease["items"]]
        return dict(lease=lease, elapsed_ms=1, delay_ms=0, pages=pages)

    for flags in (("--limit", "0"), ("--limit", "1001"), ("--after", "9007199254740992"),
                  ("--after", "1"), ("--after-id", "1"), ("--delay-ms", "0"), ("--after", "0", "--after", "0")):
        invoke("changes", *flags, folder=folder, code=2)
    invoke("export", "--after", "0", folder=folder, code=2)
    first, second = [reply(call("claim", folder=folder)) for _ in range(2)]
    second["pages"][0].update(status=0, error="CrawlError.Timeout")
    invoke("complete", folder=folder, data=json.dumps(second))
    with closing(sqlite3.connect(folder / "frontier.db")) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='frontier_changes'").fetchall()
    # Concurrent opt-in backfills a completed item while the lower ID is still leased.
    saved = call("export", folder=folder)
    with ThreadPoolExecutor(max_workers=4) as pool:
        snapshots = list(pool.map(read, [0]*4))
    assert all(rows == [dict(id=2, seq=1, result=saved)] for rows in snapshots)
    assert not read(1)
    late = dict(first, pages=[first["pages"][0], dict(first["pages"][1], status=700)])
    invoke("complete", folder=folder, data=json.dumps(late), code=2)
    assert not read(1)
    invoke("complete", folder=folder, data=json.dumps(first))
    invoke("complete", folder=folder, data=json.dumps(first), code=2)
    delta = read(1)
    assert [(item["seq"], item["id"]) for item in delta] == [(2, 1), (3, 3)], delta
    assert read(1, 1) == delta[:1] and read(2, 1) == delta[1:]
    assert not read(3)
    invoke("changes", "--after", "4", folder=folder, code=2)
    rows = [json.loads(line) for line in invoke("export", folder=folder).splitlines()]
    assert rows == [delta[0]["result"], saved, delta[1]["result"]]
    # Requeue retracts the old result. The newer completion supersedes that retraction.
    assert call("requeue", "--delay-ms", "0", folder=folder)["requeued"] == 1
    assert read(3) == [dict(seq=4, id=2, result=None)]
    fresh = reply(call("claim", folder=folder))
    assert read(3) == [dict(seq=4, id=2, result=None)]
    invoke("complete", folder=folder, data=json.dumps(fresh))
    update, = read(4)
    assert update["seq"] == 5 and update["id"] == 2 and update["result"]["status"] == 200
    assert read(3) == [update] and read(1) == read() == delta + [update]
    assert not read(5)
    assert checked_status(folder) == dict(pending=0, leased=0, succeeded=3, failed=0)
    with closing(sqlite3.connect(folder / "frontier.db")) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("SELECT count(*) FROM frontier_changes").fetchone() == (3,)


def slow_export(folder, action="export"):
    invoke("enqueue", folder=folder, data="https://example.invalid/first\n")

    def finish(value):
        lease = call("claim", folder=folder)
        item, = lease["items"]
        page = dict(id=item["id"], url=item["url"], status=200, values=[value])
        reply = dict(lease=lease, elapsed_ms=1, delay_ms=0, pages=[page])
        invoke("complete", folder=folder, data=json.dumps(reply))

    # Keep stdout blocked while a second result commits. The reader must retain
    # its original snapshot without monopolizing the coordinator lock.
    finish("x" * 500_000)
    with subprocess.Popen([binary, "frontier", action, folder], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, env=local_env) as reader:
        try:
            assert select.select([reader.stdout], [], [], 5)[0]
            assert reader.poll() is None
            invoke("enqueue", folder=folder, data="https://example.invalid/second\n")
            finish("second")
            assert checked_status(folder)["succeeded"] == 2
            assert reader.poll() is None
            data, error = reader.communicate(timeout=5)
            assert reader.returncode == 0, error
        finally:
            if reader.poll() is None:
                reader.kill()
    first, = data.splitlines()
    first_again, second = invoke(action, folder=folder).encode().splitlines()
    latest = json.loads(second)
    if action == "changes":
        assert call("changes", "--after", "1", folder=folder) == latest
        latest = latest["result"]
    assert first == first_again and latest["values"] == ["second"]


def shared_worker(folder, peer, *, replace=False, rollback=False):
    """Pause between commits and verify other processes can use the queue."""
    arrived = threading.Event()
    resume = threading.Event()

    class Held(Site):
        def do_GET(self):
            if self.path == "/held":
                arrived.set()
                if not resume.wait(timeout=15):
                    self.close_connection = True
                    return
            super().do_GET()

    with ThreadingHTTPServer(("127.0.0.1", 0), Held) as site:
        threading.Thread(target=site.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{site.server_port}"
        invoke("enqueue", folder=folder, data=f"{origin}/before\n{origin}/held\n")
        if rollback:
            with closing(sqlite3.connect(folder / "frontier.db")) as db:
                assert db.execute("PRAGMA journal_mode=DELETE").fetchone() == ("delete",)
        args = [binary, "frontier", "work", folder, "--jobs", "1", "--delay-ms", "0"]
        with subprocess.Popen(args, env=local_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as worker:
            try:
                assert arrived.wait(timeout=5), "second lease did not reach the server"
                if not rollback:
                    # A single idle WAL writer leaves its committed frames on disk.
                    assert (folder / "frontier.db-wal").stat().st_size > 0
                held = dict(pending=1, leased=1, succeeded=1, failed=0)
                assert checked_status(folder) == held
                assert call("export", folder=folder)["url"] == f"{origin}/before"
                if replace:
                    original = folder.rename(folder.with_name("moved-queue"))
                    invoke("enqueue", folder=folder, data=f"{origin}/replacement\n")
                elif not rollback:
                    # Enable tracking after the first commit. A different worker
                    # can process a peer origin and leave more work for this one.
                    assert call("changes", folder=folder)["id"] == 1
                    invoke("enqueue", folder=folder, data=f"{peer}/peer\n{origin}/added\n")
                    assert call("work", "--limit", "1", "--delay-ms", "0", folder=folder) == dict(
                        processed=1, failed=0)
                    assert checked_status(folder) == dict(pending=2, leased=1, succeeded=2, failed=0)
                    assert call("changes", "--after", "1", folder=folder)["id"] == 3
                assert worker.poll() is None
                resume.set()
                output, error = worker.communicate(timeout=5)
                if replace:
                    assert worker.returncode == 2, (output, error)
                    assert checked_status(original) == held
                    assert checked_status(folder) == dict(pending=1, leased=0, succeeded=0, failed=0)
                    return
                assert worker.returncode == 0, error
                assert json.loads(output) == dict(processed=2 if rollback else 3, failed=0)
                assert checked_status(folder) == dict(
                    pending=0, leased=0, succeeded=2 if rollback else 4, failed=0)
                if not rollback:
                    changes = invoke("changes", folder=folder).splitlines()
                    assert [json.loads(row)["id"] for row in changes] == [1, 3, 2, 4]
            finally:
                resume.set()
                if worker.poll() is None:
                    worker.kill()
                site.shutdown()


def kill_worker(folder, origin):
    # Synchronize on a real in-flight HTTP request, not process startup time.
    invoke("enqueue", folder=folder, data=f"{origin}/slow\n{origin}/other\n")
    with subprocess.Popen(
        [binary, "frontier", "work", folder, "--jobs", "2", "--delay-ms", "0", "--lease-ms", "1200"],
        env=local_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ) as worker:
        try:
            assert started.wait(timeout=5), "worker never requested a page"
            if os.name == "posix":
                assert (folder / "frontier.db-wal").stat().st_size > 0
            assert worker.poll() is None
        finally:
            worker.kill()
            worker.wait(timeout=5)
    assert call("status", folder=folder) == {
        "pending": 2, "leased": 2, "succeeded": 0, "failed": 0,
    }
    assert call("claim", folder=folder) is None
    # Recover the original two-item lease at a smaller width.
    deadline = time.monotonic() + 5
    while call("status", folder=folder)["leased"]:
        assert time.monotonic() < deadline, "worker lease did not expire"
        time.sleep(0.05)
    released.set()
    assert call("work", "--delay-ms", "0", "--jobs", "1", folder=folder) == {
        "processed": 2, "failed": 0,
    }
    rows = [json.loads(line) for line in invoke("export", folder=folder).splitlines()]
    assert [row["values"] for row in rows] == [["Page /slow"], ["Page /other"]], rows


def interrupt_second_lease(folder):
    """Keep a peer's connection open while another worker loses its second lease."""
    peer_ready = threading.Event()
    interrupted = threading.Event()
    resume = threading.Event()
    visits = Counter()

    class Gated(Site):
        def do_GET(self):
            if self.path != "/robots.txt":
                visits[self.path] += 1
            if self.path == "/peer":
                peer_ready.set()
                if not resume.wait(timeout=20):
                    self.close_connection = True
                    return
            if self.path == "/interrupted" and not interrupted.is_set():
                interrupted.set()
                resume.wait(timeout=20)
                self.close_connection = True
                return
            super().do_GET()

    def start(*flags):
        return subprocess.Popen(
            [binary, "frontier", "work", folder, "--jobs", "1", "--limit", "2",
             "--delay-ms", "0", "--retries", "0", *flags],
            env=local_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    address = ("127.0.0.1", 0)
    with ThreadingHTTPServer(address, Gated) as other, ThreadingHTTPServer(address, Gated) as site:
        for server in (other, site):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{site.server_port}"
        invoke("enqueue", folder=folder, data=f"http://127.0.0.1:{other.server_port}/peer\n")
        assert not invoke("changes", folder=folder)
        with start("--timeout-ms", "30000") as peer:
            try:
                assert peer_ready.wait(timeout=5), "peer did not start its lease"
                invoke("enqueue", folder=folder, data=f"{origin}/first\n{origin}/interrupted\n")
                with start("--lease-ms", "2500") as worker:
                    try:
                        assert interrupted.wait(timeout=5), "second lease did not reach the server"
                        assert worker.poll() is None
                    finally:
                        worker.kill()
                        worker.wait(timeout=5)
                assert checked_status(folder) == dict(pending=2, leased=2, succeeded=1, failed=0)
                first = call("export", folder=folder)
                assert first["id"] == 2 and first["values"] == ["Page /first"]
                # The peer still owns its lease. Wait for only the interrupted one to expire.
                deadline = time.monotonic() + 8
                while call("status", folder=folder)["leased"] == 2:
                    assert time.monotonic() < deadline, "second lease did not expire"
                    time.sleep(0.05)
                assert checked_status(folder) == dict(pending=2, leased=1, succeeded=1, failed=0)
                assert peer.poll() is None
                resume.set()
                output, error = peer.communicate(timeout=8)
                assert peer.returncode == 0, error
                assert json.loads(output) == dict(processed=2, failed=0)
                assert checked_status(folder) == dict(pending=0, leased=0, succeeded=3, failed=0)
                rows = [json.loads(line) for line in invoke("export", folder=folder).splitlines()]
                assert rows[1] == first
                assert [row["values"] for row in rows] == [["Page /peer"], ["Page /first"], ["Page /interrupted"]]
                changes = invoke("changes", folder=folder).splitlines()
                assert [json.loads(line)["id"] for line in changes] == [2, 1, 3]
                assert visits == {"/peer": 1, "/first": 1, "/interrupted": 2}, visits
                # The second ticket expired. Only the retried task should have a newer one.
                with closing(sqlite3.connect((folder / "frontier.db").as_uri() + "?mode=ro", uri=True)) as db:
                    tickets = db.execute("SELECT id,ticket FROM queue ORDER BY id").fetchall()
                    assert tickets == [(1, 1), (2, 1), (3, 3)], tickets
            finally:
                resume.set()
                if peer.poll() is None:
                    peer.kill()
                other.shutdown()
                site.shutdown()


def kill_writer(folder):
    # Keep stdin open so the first chunk commits but the tail cannot commit.
    # An abrupt exit leaves WAL recovery to the next process.
    seeds = "".join(f"https://example.invalid/{i}\n" for i in range(12288))
    with subprocess.Popen(
        [binary, "frontier", "enqueue", folder], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=local_env,
    ) as writer:
        try:
            writer.stdin.write(seeds.encode())
            writer.stdin.flush()
            deadline = time.monotonic() + 10
            while call("status", folder=folder)["pending"] != 8192:
                assert time.monotonic() < deadline, "no committed chunk"
                time.sleep(0.05)
            assert writer.poll() is None
        finally:
            writer.kill()
            writer.wait(timeout=5)
    assert checked_status(folder)["pending"] == 8192
    invoke("enqueue", folder=folder, data=seeds)
    assert checked_status(folder)["pending"] == 12288
    with sqlite3.connect(folder / "frontier.db") as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("SELECT count(DISTINCT url) FROM queue").fetchone() == (12288,)


def mixed_results(folder, origin):
    invoke("enqueue", folder=folder, data=f"{origin}/ok\n{origin}/partial\n{origin}/private\n")
    lease = call("claim", "--jobs", "3", folder=folder)
    assert len(lease["items"]) == 3
    reply = run_claim(lease)
    invoke("complete", folder=folder, data=json.dumps(reply))
    rows = [json.loads(line) for line in invoke("export", folder=folder).splitlines()]
    ok, partial, blocked = rows
    assert ok["status"] == 200 and ok["values"] == ["Page /ok"] and not ok["error"], rows
    assert partial["status"] == 206 and partial["error"] and not partial["values"], rows
    assert blocked["status"] == 0 and "Robots" in blocked["error"] and not blocked["values"], rows
    assert not seen["/private"], seen
    assert checked_status(folder) == {
        "pending": 0, "leased": 0, "succeeded": 1, "failed": 2,
    }


def redirects(folder, origin):
    seeds = ["/redirect-a", "/redirect-b", "/target", "/redirect-new", "/redirect-forbidden"]
    invoke("enqueue", data="".join(origin + path + "\n" for path in seeds), folder=folder)
    assert call("work", "--delay-ms", "0", "--jobs", "4", folder=folder, code=1) == {
        "processed": 6, "failed": 1,
    }
    assert seen["/target"] == seen["/target-new"] == 1 and not seen["/private"]
    pages = [json.loads(line) for line in invoke("export", folder=folder).splitlines()]
    assert [row["redirect"] for row in pages[:2]] == [origin+"/target"]*2
    assert pages[2]["values"] == ["Page /target"] and pages[-1]["values"] == ["Page /target-new"]
    assert pages[4]["error"] and pages[4]["redirect"] == ""
    assert checked_status(folder) == dict(pending=0, leased=0, succeeded=5, failed=1)


def pool_startup(folder, origin):
    # A missing local executable cannot have received a request. The CLI must
    # return the unstarted batch even if earlier work already committed.
    helper = folder.parent / "missing-pool"
    secure = "https://worker.invalid"
    invoke("enqueue", "--depth", "1", folder=folder, data=f"{secure}/retry\n{secure}/next\n")
    initial = call("claim", "--jobs", "1", folder=folder)
    failed = dict(id=1, url=secure + "/retry", status=0, error="CrawlError.Timeout")
    reply = dict(lease=initial, elapsed_ms=1, delay_ms=0, pages=[failed])
    invoke("complete", folder=folder, data=json.dumps(reply))
    assert call("requeue", "--delay-ms", "0", folder=folder)["requeued"] == 1
    invoke("enqueue", folder=folder, data=origin + "/before-pool\n")
    assert not invoke("changes", folder=folder)
    flags = ("--https-pool", helper, "--delay-ms", "0", "--retries", "0")
    assert not invoke("work", *flags, folder=folder, code=2)
    assert checked_status(folder) == dict(pending=2, leased=0, succeeded=1, failed=0)
    assert call("changes", folder=folder)["result"]["values"] == ["Page /before-pool"]
    with closing(sqlite3.connect(folder / "frontier.db")) as db:
        rows = db.execute("SELECT ticket,result FROM queue WHERE state=0 ORDER BY id").fetchall()
        assert rows[0][0] == 0 and json.loads(rows[0][1])["error"] == failed["error"]
        assert rows[1] == (0, None)

    # A remote worker owns no queue. The coordinator can still use the original
    # claim after remote setup fails, and must reject the earlier stale reply.
    claim = call("claim", folder=folder)
    assert claim["ticket"] > initial["ticket"] + 1 and claim["items"][0] == initial["items"][0]
    assert [item["id"] for item in claim["items"]] == [1, 2]
    invoke("execute", *flags, folder="-", data=json.dumps(claim), code=2)
    invoke("complete", folder=folder, data=json.dumps(reply), code=2)
    assert checked_status(folder)["leased"] == 2
    assert call("release", "--delay-ms", "0", folder=folder, data=json.dumps(claim)) == {"released": 2}

    helper.write_text(f"#!{sys.executable}\n" + r"""
import struct
import sys

for line in sys.stdin:
    protocol, count, _, _ = line.split()
    assert protocol == "BSP1"
    for _ in range(int(count)):
        url = sys.stdin.readline().strip()
        if url.endswith("/broken"):
            sys.exit(1)
        body = b"User-agent: *\nAllow: /\n" if url.endswith("/robots.txt") else b"<title>Resumed</title>"
        sys.stdout.buffer.write(struct.pack("<7I", 0, 200, 0, 0, 0, 0, len(body)) + body)
    sys.stdout.buffer.flush()
""")
    helper.chmod(0o700)
    assert call("work", *flags, folder=folder) == dict(processed=2, failed=0)
    assert checked_status(folder) == dict(pending=0, leased=0, succeeded=3, failed=0)
    rows = [json.loads(line) for line in invoke("export", folder=folder).splitlines()]
    assert [row["values"] for row in rows] == [["Resumed"], ["Resumed"], ["Page /before-pool"]]

    # Once the helper has accepted a URL, a failed exchange must retain its lease.
    invoke("enqueue", folder=folder, data=secure + "/broken\n")
    invoke("work", *flags, folder=folder, code=2)
    assert checked_status(folder) == dict(pending=1, leased=1, succeeded=3, failed=0)
    assert call("claim", folder=folder) is None


def expired_delay(folder, origin):
    invoke("enqueue", folder=folder, data=origin + "/late\n")
    invoke("work", "--lease-ms", "100", "--delay-ms", "350", folder=folder, code=2)
    assert not seen["/late"], seen
    assert call("status", folder=folder)["pending"] == 1
    assert not invoke("export", folder=folder)


def fair_schedule(folder):
    # The origin with the lower sort key wins the first claim. Blocked paths
    # incur a robots delay between batches without a separate page fetch.
    with ThreadingHTTPServer(("127.0.0.1", 0), Site) as a, ThreadingHTTPServer(("127.0.0.1", 0), Site) as b:
        slow, fast = sorted((a, b), key=lambda site: str(site.server_port))
        slow.delayed = True
        slow.robots_at = []
        for site in (a, b):
            threading.Thread(target=site.serve_forever, daemon=True).start()
        delayed = f"http://127.0.0.1:{slow.server_port}"
        ready = f"http://127.0.0.1:{fast.server_port}"
        invoke("enqueue", folder=folder,
               data=f"{delayed}/private-1\n{delayed}/private-2\n{ready}/available\n")

        def deadline():
            with closing(sqlite3.connect(folder / "frontier.db")) as db:
                return db.execute("SELECT due FROM origins WHERE origin=?", (delayed,)).fetchone()[0]

        try:
            flags = ("--delay-ms", "0", "--jobs", "1")
            assert call("work", *flags, "--limit", "2", folder=folder, code=1) == dict(processed=2, failed=1)
            due = deadline()
            assert time.time_ns() // 1_000_000 < due, "ready origin waited for the other site's delay"
            assert seen["/available"] == 1 and call("claim", folder=folder) is None
            # Local work waits for the outstanding cooldown, then exits as soon as drained.
            assert call("work", *flags, folder=folder, code=1) == dict(processed=1, failed=1)
            assert len(slow.robots_at) == 2 and slow.robots_at[1] >= due
            assert time.time_ns() // 1_000_000 < deadline(), "worker slept after the queue drained"
            assert checked_status(folder) == dict(pending=0, leased=0, succeeded=1, failed=2)
        finally:
            a.shutdown()
            b.shutdown()


def recover_while_waiting(folder, origin):
    invoke("enqueue", folder=folder, data="https://delayed.invalid/later\n")
    delayed = call("claim", folder=folder)
    # If every pending task is leased, work must exit.
    assert call("work", folder=folder) == dict(processed=0, failed=0)
    invoke("release", "--delay-ms", "60000", folder=folder, data=json.dumps(delayed))

    # The short lease must become eligible before the other site's long cooldown.
    invoke("enqueue", folder=folder, data=origin + "/expired-slot\n")
    lost = call("claim", "--lease-ms", "1200", folder=folder)
    assert lost["origin"] == origin
    args = [binary, "frontier", "work", folder, "--limit", "1", "--delay-ms", "0"]
    first = subprocess.run(args, env=local_env, capture_output=True, timeout=5, check=True)
    assert json.loads(first.stdout) == dict(processed=1, failed=0)
    assert time.time_ns() // 1_000_000 >= lost["expires"]
    assert seen["/expired-slot"] == 1
    invoke("release", folder=folder, data=json.dumps(lost), code=2)

    # An explicit hand-back can also move a deadline up while work is waiting.
    invoke("enqueue", folder=folder, data=origin + "/returned-slot\n")
    held = call("claim", folder=folder)
    assert held["origin"] == origin and call("claim", folder=folder) is None
    with subprocess.Popen(args, env=local_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as worker:
        try:
            time.sleep(0.2)
            assert worker.poll() is None and not seen["/returned-slot"]
            invoke("release", "--delay-ms", "0", folder=folder, data=json.dumps(held))
            output, error = worker.communicate(timeout=5)
            assert worker.returncode == 0 and json.loads(output) == dict(processed=1, failed=0), error
        finally:
            if worker.poll() is None:
                worker.kill()
    assert seen["/returned-slot"] == 1 and call("claim", folder=folder) is None
    assert checked_status(folder) == dict(pending=1, leased=0, succeeded=2, failed=0)


def wait_for_same_origin(folder, origin):
    # An active origin may have more pending work than its current lease.
    invoke("enqueue", folder=folder, data=f"{origin}/claimed\n{origin}/after-claim\n")
    held = call("claim", "--lease-ms", "300000", "--jobs", "1", folder=folder)
    assert checked_status(folder) == dict(pending=2, leased=1, succeeded=0, failed=0)
    assert call("claim", folder=folder) is None
    args = [binary, "frontier", "work", folder, "--delay-ms", "0"]
    with subprocess.Popen(args, env=local_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as worker:
        try:
            time.sleep(0.2)
            assert worker.poll() is None and not seen["/after-claim"]
            reply = run_claim(held)
            invoke("complete", folder=folder, data=json.dumps(reply))
            output, error = worker.communicate(timeout=5)
            assert worker.returncode == 0 and json.loads(output) == dict(processed=1, failed=0), error
        finally:
            if worker.poll() is None:
                worker.kill()
    assert seen["/claimed"] == seen["/after-claim"] == 1
    assert checked_status(folder) == dict(pending=0, leased=0, succeeded=2, failed=0)

    # An abandoned claim must not strand either task. Reclaim a smaller
    # prefix so the second pending task still has its old nonzero ticket.
    invoke("enqueue", folder=folder, data=f"{origin}/lost-first\n{origin}/lost-second\n")
    wider = call("claim", "--jobs", "2", folder=folder)
    with closing(sqlite3.connect(folder / "frontier.db")) as db, db:
        db.execute("UPDATE origins SET due=0 WHERE origin=?", (origin,))
    lost = call("claim", "--jobs", "1", "--lease-ms", "1200", folder=folder)
    assert lost["ticket"] > wider["ticket"]
    result = subprocess.run(args, env=local_env, capture_output=True, timeout=6, check=True)
    assert json.loads(result.stdout) == dict(processed=2, failed=0)
    assert time.time_ns() // 1_000_000 >= lost["expires"]
    assert seen["/lost-first"] == seen["/lost-second"] == 1
    assert checked_status(folder) == dict(pending=0, leased=0, succeeded=4, failed=0)
    invoke("release", folder=folder, data=json.dumps(lost), code=2)


def robots_timeout(folder):
    recovered = threading.Event()
    requests = []

    class TimedSite(Site):
        def do_GET(self):
            requests.append((self.server.server_port, self.path))
            if self.server is slow and self.path == "/robots.txt" and not recovered.is_set():
                self.close_connection = True
                recovered.wait(timeout=5)
                return
            super().do_GET()

    bind = ("127.0.0.1", 0)
    with ThreadingHTTPServer(bind, TimedSite) as a, ThreadingHTTPServer(bind, TimedSite) as b:
        slow, fast = sorted((a, b), key=lambda site: str(site.server_port))
        for site in (a, b):
            threading.Thread(target=site.serve_forever, daemon=True).start()
        stalled = f"http://127.0.0.1:{slow.server_port}"
        healthy = f"http://127.0.0.1:{fast.server_port}"
        try:
            invoke("enqueue", folder=folder, data=f"{stalled}/private\n{stalled}/recoverable\n{healthy}/ready\n")
            result = call("work", "--jobs", "2", "--delay-ms", "0", "--timeout-ms", "250",
                          "--retries", "0", "--lease-ms", "10000", "--robots-ttl-ms", "60000",
                          folder=folder, code=1)
            assert result == dict(processed=3, failed=2)
            assert requests == [(slow.server_port, "/robots.txt"), (fast.server_port, "/robots.txt"),
                                (fast.server_port, "/ready")], requests
            assert checked_status(folder) == dict(pending=0, leased=0, succeeded=1, failed=2)
            rows = [json.loads(line) for line in invoke("export", folder=folder).splitlines()]
            assert all(row["status"] == 0 and row["error"] == "CrawlError.Timeout" for row in rows[:2])
            assert rows[2]["values"] == ["Page /ready"]

            recovered.set()
            assert call("requeue", "--delay-ms", "0", folder=folder)["requeued"] == 2
            claim = call("claim", folder=folder)
            assert [item["id"] for item in claim["items"]] == [row["id"] for row in rows[:2]]
            reply = run_claim(claim)
            invoke("complete", folder=folder, data=json.dumps(reply))
            assert requests[3:] == [(slow.server_port, "/robots.txt"), (slow.server_port, "/recoverable")]
            assert reply["pages"][0]["error"] == "CrawlError.Robots"
            assert reply["pages"][1]["values"] == ["Page /recoverable"]
            assert checked_status(folder) == dict(pending=0, leased=0, succeeded=2, failed=1)
            assert call("requeue", folder=folder)["requeued"] == 0
        finally:
            recovered.set()
            a.shutdown()
            b.shutdown()


def retry_hints(root):
    class Limited(Site):
        def do_GET(self):
            throttled = self.path == site.endpoint
            body = b"busy" if throttled else b"User-agent: *\nDisallow: /private\n"
            self.send_response(429 if throttled else 200)
            if throttled:
                self.send_header("Retry-After", site.hint)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Limited) as site:
        threading.Thread(target=site.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{site.server_port}/item"
        try:
            for n, (endpoint, hint) in enumerate([
                ("/item", "30"), ("/robots.txt", "30"), ("/item", "61"),
                ("/item", "invalid"), ("/robots.txt", "90")
            ]):
                site.endpoint, site.hint = endpoint, hint
                folder = root / f"cooldown-{n}"
                invoke("enqueue", folder=folder, data=url+"\n")
                lease = call("claim", folder=folder)
                reply = call("execute", "--retries", "0", "--delay-ms", "0",
                             folder="-", data=json.dumps(lease))
                assert "deferred" not in reply
                assert reply["delay_ms"] == (30000 if hint == "30" else 0), reply
                invoke("complete", folder=folder, data=json.dumps(reply))
                count = call("requeue", "--delay-ms", "0", folder=folder)["requeued"]
                assert count == int(hint == "30")
                assert call("claim", folder=folder) is None
                assert checked_status(folder)["pending"] == count
        finally:
            site.shutdown()


def serial_lease(folder):
    # One request fits a lease. Two scheduled waits alone exceed it. Without a
    # partial commit every restart fetches the first URL and loses that result.
    with ThreadingHTTPServer(("127.0.0.1", 0), Site) as site:
        site.delayed = True
        site.robots_at = []
        threading.Thread(target=site.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{site.server_port}"
        paths = ("/paced-a", "/paced-b", "/paced-c")
        flags = ("--jobs", "3", "--lease-ms", "2700")
        try:
            invoke("enqueue", folder=folder, data="".join(origin + path + "\n" for path in paths))
            assert not invoke("changes", folder=folder)
            lease = call("claim", *flags, folder=folder)
            reply = run_claim(lease)
            assert reply["deferred"] == 2 and reply["crawl_delay_ms"] == reply["delay_ms"] == 1500
            first, = reply["pages"]
            assert first["values"] == ["Page /paced-a"] and not first["error"]
            assert [seen[p] for p in paths] == [1, 0, 0]
            wrong = [*lease["items"][:-1], dict(lease["items"][-1], remaining=1)]
            for bad in (
                {k: v for k, v in reply.items() if k != "crawl_delay_ms"},
                dict(reply, crawl_delay_ms=0), dict(reply, crawl_delay_ms=1501),
                dict(reply, elapsed_ms=1499), dict(reply, deferred=1),
                dict(reply, lease=dict(lease, items=wrong)),
            ):
                invoke("complete", folder=folder, data=json.dumps(bad), code=2)
            before = time.time_ns() // 1_000_000
            invoke("complete", folder=folder, data=json.dumps(reply))
            invoke("complete", folder=folder, data=json.dumps(reply), code=2)
            assert checked_status(folder) == dict(pending=2, leased=0, succeeded=1, failed=0)
            assert call("changes", folder=folder)["result"] == first
            with closing(sqlite3.connect(folder / "frontier.db")) as db:
                due, = db.execute("SELECT due FROM origins").fetchone()
                assert due >= before + 1500
                assert db.execute("SELECT id,ticket FROM queue WHERE state=0 ORDER BY id").fetchall() == [
                    (2, 0), (3, 0)]
            # The local worker has a budget of two visits. It must commit one,
            # wait, and take a new lease for the last visit without a requeue.
            assert call("work", *flags, "--delay-ms", "0", "--limit", "2", folder=folder) == {
                "processed": 2, "failed": 0}
            assert checked_status(folder) == dict(pending=0, leased=0, succeeded=3, failed=0)
            assert len(site.robots_at) == 3 and site.robots_at[1] >= due
            assert [seen[p] for p in paths] == [1, 1, 1]
            rows = [json.loads(line) for line in invoke("export", folder=folder).splitlines()]
            assert [row["values"] for row in rows] == [["Page " + p] for p in paths]
        finally:
            site.shutdown()


def retry_lease(root):
    # A valid Retry-After can outlast a short lease. Keep the last replies
    # from the whole wave without retrying another slot during that pause.
    hits = Counter()

    class Paused(Site):
        def do_GET(self):
            hits[self.path] += 1
            status, hint = 200, None
            body = b"<title>OK</title>"
            if self.path == "/robots.txt":
                body = b"User-agent: *\nDisallow: /private\n"
                if site.serial:
                    body += b"Crawl-delay: 0.01\n"
            if self.path == site.endpoint:
                status, hint = 429, "30"
            elif self.path == "/busy":
                status = 503
            elif self.path == "/brief" and hits[self.path] == 1:
                status, hint = 503, "1"
            self.send_response(status)
            if hint:
                self.send_header("Retry-After", hint)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Paused) as site:
        threading.Thread(target=site.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{site.server_port}"
        flags = ("--jobs", "4", "--lease-ms", "5000")
        try:
            for name in ("wave", "robots", "serial", "no-retries"):
                hits.clear()
                site.serial = name in ("serial", "no-retries")
                site.endpoint = "/robots.txt" if name == "robots" else "/limited"
                folder = root / ("lease-" + name)
                paths = ("/ok", "/limited", "/later", "/busy")
                invoke("enqueue", folder=folder, data="".join(origin + path + "\n" for path in paths))
                assert not invoke("changes", folder=folder)
                before = time.time_ns() // 1_000_000
                if site.serial:
                    lease = call("claim", *flags, folder=folder)
                    reply = call("execute", "--retries", "0" if name == "no-retries" else "2",
                                 "--delay-ms", "0", folder="-", data=json.dumps(lease))
                    assert "crawl_delay_ms" not in reply
                    assert reply["deferred"] == 2 and reply["delay_ms"] == 30000
                    ok, limited = reply["pages"]
                    assert not hits["/later"] and not hits["/busy"]
                    wrong_tail = [*lease["items"][:-1], dict(lease["items"][-1], remaining=1)]
                    for bad in (
                        {k: v for k, v in reply.items() if k != "deferred"},
                        dict(reply, deferred=1), dict(reply, delay_ms=0),
                        dict(reply, pages=[ok, dict(limited, status=200, error="")]),
                        dict(reply, pages=[ok, dict(limited, error="CrawlError.Timeout")]),
                        dict(reply, lease=dict(lease, items=wrong_tail)),
                    ):
                        invoke("complete", folder=folder, data=json.dumps(bad), code=2)
                    assert not invoke("export", folder=folder) and not invoke("changes", folder=folder)
                    assert checked_status(folder) == dict(pending=4, leased=4, succeeded=0, failed=0)
                    invoke("complete", folder=folder, data=json.dumps(reply))
                    invoke("complete", folder=folder, data=json.dumps(reply), code=2)
                    assert checked_status(folder) == dict(pending=2, leased=0, succeeded=1, failed=1)
                    assert hits == Counter({"/robots.txt": 1, "/ok": 1, "/limited": 1})
                else:
                    result = call("work", *flags, "--delay-ms", "0", folder=folder, code=1)
                    failed = 4 if name == "robots" else 2
                    assert result == dict(processed=4, failed=failed)
                    assert hits == Counter(["/robots.txt"] if name == "robots" else ["/robots.txt", *paths])
                    assert checked_status(folder) == dict(pending=0, leased=0, succeeded=4-failed, failed=failed)
                rows = [json.loads(line) for line in invoke("export", folder=folder).splitlines()]
                changes = [json.loads(line) for line in invoke("changes", folder=folder).splitlines()]
                assert [row["result"] for row in changes] == rows
                assert [row["status"] for row in rows] == (
                    [429] * 4 if name == "robots" else [200, 429] if site.serial else [200, 429, 200, 503]
                )
                assert rows[1]["error"] == "CrawlError.Status { 0: 429 }"
                if name != "robots":
                    assert rows[0]["values"] == ["OK"]
                if not site.serial:
                    assert call("requeue", "--delay-ms", "0", folder=folder)["requeued"] == failed
                assert call("claim", folder=folder) is None
                with closing(sqlite3.connect(folder / "frontier.db")) as db, db:
                    due, = db.execute("SELECT due FROM origins").fetchone()
                    assert due >= before + 30000
                    if site.serial:
                        # Advance the fixture past the pause. Only unattempted
                        # tasks should be claimable, with their original IDs.
                        db.execute("UPDATE origins SET due=0")
                if site.serial:
                    next_lease = call("claim", folder=folder)
                    assert next_lease["items"] == lease["items"][2:]
                    assert next_lease["ticket"] > lease["ticket"]

            # A retry that fits still runs and supersedes the first failure.
            site.serial = False
            folder = root / "brief-pause"
            invoke("enqueue", folder=folder, data=origin + "/brief\n")
            before = time.monotonic()
            result = call("work", *flags, "--delay-ms", "0", folder=folder)
            assert result == dict(processed=1, failed=0) and hits["/brief"] == 2
            assert time.monotonic() - before >= 1
            assert call("export", folder=folder)["values"] == ["OK"]
        finally:
            site.shutdown()


def retry_http(folder):
    hits = Counter()

    class RetrySite(Site):
        def do_GET(self):
            hits[self.path] += 1
            code = 200
            body = b"<title>Recovered</title>"
            if self.path == "/robots.txt":
                body = b"User-agent: *\nDisallow: /denied\n"
                if hits[self.path] >= 3:
                    body += b"Disallow: /limited\n"
            elif self.path == "/recover" and hits[self.path] == 1:
                code = 503
            elif self.path == "/limited":
                code = 429
            elif self.path == "/missing":
                code = 404
            self.send_response(code)
            self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), RetrySite) as site:
        threading.Thread(target=site.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{site.server_port}"
        seeds = "".join(origin + path + "\n" for path in ("/recover", "/limited", "/denied", "/missing"))
        invoke("enqueue", "--depth", "2", folder=folder, data=seeds)
        flags = ("--delay-ms", "0", "--retries", "0")
        try:
            assert call("work", *flags, folder=folder, code=1) == dict(processed=4, failed=4)
            # Duplicate seeds cannot opt in to a retry. Requeue uses the original IDs.
            invoke("enqueue", folder=folder, data=seeds)
            assert checked_status(folder)["pending"] == 0
            before = time.time_ns() // 1_000_000
            first = call("requeue", "--limit", "1", folder=folder)
            assert first == dict(requeued=1, skipped_active=0, next_after_id=1)
            with closing(sqlite3.connect(folder / "frontier.db")) as db:
                first_due, = db.execute("SELECT due FROM origins").fetchone()
                assert first_due >= before + 1000
            second = call("requeue", "--after-id", "1", "--delay-ms", "0", folder=folder)
            assert second == dict(requeued=1, skipped_active=0, next_after_id=0)
            assert call("requeue", folder=folder)["requeued"] == 0
            with closing(sqlite3.connect(folder / "frontier.db")) as db:
                due, = db.execute("SELECT due FROM origins").fetchone()
                assert due >= first_due
                # The original second may have elapsed during the subprocess calls.
                # Keep the claim check inside a cooldown, then restore the real deadline.
                with db:
                    db.execute("UPDATE origins SET due=?", (time.time_ns() // 1_000_000 + 60000,))
                try:
                    assert call("claim", folder=folder) is None
                finally:
                    with db:
                        db.execute("UPDATE origins SET due=?", (due,))
            assert checked_status(folder) == dict(pending=2, leased=0, succeeded=0, failed=2)
            assert [json.loads(x)["id"] for x in invoke("export", folder=folder).splitlines()] == [3, 4]
            # The second retry sees a changed policy despite the local worker's cache.
            result = call("work", *flags, "--jobs", "1", "--robots-ttl-ms", "60000", folder=folder, code=1)
            assert result == dict(processed=2, failed=1)
            assert hits == Counter({"/robots.txt": 3, "/recover": 2, "/limited": 1, "/missing": 1})
            rows = [json.loads(x) for x in invoke("export", folder=folder).splitlines()]
            assert [row["id"] for row in rows] == [1, 2, 3, 4]
            assert rows[0]["values"] == ["Recovered"] and "Robots" in rows[1]["error"]
            assert checked_status(folder) == dict(pending=0, leased=0, succeeded=1, failed=3)
            assert call("requeue", folder=folder)["requeued"] == 0
        finally:
            site.shutdown()


def retry_leases(folder):
    origin = "https://lease.invalid"
    invoke("enqueue", "--depth", "3", folder=folder, data="".join(f"{origin}/{i}\n" for i in range(13)))
    for flag, value in (("--limit", "0"), ("--limit", "1001"), ("--delay-ms", "60001"),
                        ("--after-id", "9007199254740992"), ("--jobs", "1"), ("--retries", "0")):
        invoke("requeue", flag, value, folder=folder, code=2)
    lease = call("claim", "--jobs", "12", folder=folder)
    errors = [(s, f"CrawlError.Status {{ 0: {s} }}") for s in (408, 429, 500, 502, 503, 504)]
    errors += [(0, "CrawlError.Timeout"), (0, "CrawlError.Transport"), (0, "CrawlError.Url"),
               (429, "CrawlError.Robots"), (0, "CrawlError.Limit"), (503, "unknown")]
    pages = [dict(id=i["id"], url=i["url"], status=s, error=e)
             for i, (s, e) in zip(lease["items"], errors, strict=True)]
    old = json.dumps(dict(lease=lease, pages=pages, elapsed_ms=1, delay_ms=0))
    invoke("complete", folder=folder, data=old)
    active = call("claim", folder=folder)
    assert call("requeue", folder=folder) == dict(requeued=0, skipped_active=8, next_after_id=0)
    assert checked_status(folder) == dict(pending=1, leased=1, succeeded=0, failed=12)
    item, = active["items"]
    last = dict(id=item["id"], url=item["url"], status=200)
    invoke("complete", folder=folder, data=json.dumps(dict(lease=active, pages=[last], elapsed_ms=1, delay_ms=0)))

    def retry(_):
        return call("requeue", "--limit", "2", "--delay-ms", "0", folder=folder)["requeued"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sorted(pool.map(retry, range(6))) == [0, 0, 2, 2, 2, 2]
    assert checked_status(folder) == dict(pending=8, leased=0, succeeded=1, failed=4)
    fresh = call("claim", "--jobs", "16", folder=folder)
    assert fresh["items"] == lease["items"][:8] and fresh["ticket"] > active["ticket"]
    invoke("complete", folder=folder, data=old, code=2)
    assert checked_status(folder)["leased"] == 8


def retry_sparse(folder):
    # Model a queue with current counters but no retry index. Include successes
    # before, between and after the two eligible failures and a permanent one.
    origin = "https://sparse.invalid"
    urls = [f"{origin}/{i}" for i in range(1, 2049)]
    invoke("enqueue", folder=folder, data="\n".join(urls))
    failures = {513: "CrawlError.Timeout", 1025: "CrawlError.Robots", 1537: "CrawlError.Transport"}
    rows = []
    for i, url in enumerate(urls, 1):
        error = failures.get(i, "")
        result = dict(id=i, url=url, status=0 if error else 200, error=error)
        rows.append((2 if error else 1, json.dumps(result), i))
    path = folder / "frontier.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP INDEX queue_failed")
        db.executemany("UPDATE queue SET state=?,result=? WHERE id=?", rows)
        db.execute("UPDATE origins SET ready=0")
        db.execute("UPDATE frontier_counts SET pending=0,succeeded=2045,failed=3")
    invoke("enqueue", folder=folder, data=urls[0] + "\n")
    assert checked_status(folder) == dict(pending=0, leased=0, succeeded=2045, failed=3)
    with closing(sqlite3.connect(path)) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='queue_failed'").fetchone()

    first = call("requeue", "--limit", "1", folder=folder)
    assert first == dict(requeued=1, skipped_active=0, next_after_id=513)
    with closing(sqlite3.connect(path)) as db:
        version = db.execute("PRAGMA schema_version").fetchone()
        assert any(name == "queue_failed" and partial
                   for _, name, _, _, partial in db.execute("PRAGMA index_list(queue)"))
        for columns, tail in (("id,url,origin,result", "ORDER BY id LIMIT 16"), ("id", "LIMIT 1")):
            sql = f"SELECT {columns} FROM queue INDEXED BY queue_failed WHERE state=2 AND id>? {tail}"
            plan = db.execute("EXPLAIN QUERY PLAN " + sql, (first["next_after_id"],)).fetchall()
            assert any("SEARCH" in row[3] and "queue_failed" in row[3] for row in plan), plan

    last = call("requeue", "--limit", "1", "--after-id", str(first["next_after_id"]), folder=folder)
    assert last == dict(requeued=1, skipped_active=0, next_after_id=0)
    assert checked_status(folder) == dict(pending=2, leased=0, succeeded=2045, failed=1)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA schema_version").fetchone() == version
        assert db.execute("SELECT state,result,id FROM queue ORDER BY id").fetchall() == [
            (0 if i in (513, 1537) else state, result, i) for state, result, i in rows
        ]


def retry_pages(folder):
    # Seed old-style failed rows without making a thousand HTTP requests.
    origin = "https://pages.invalid"
    urls = [f"{origin}/{i}" for i in range(1002)]
    invoke("enqueue", folder=folder, data="\n".join(urls))
    rows = []
    for i, url in enumerate(urls, 1):
        error = "CrawlError.Timeout" if i > 1000 else "CrawlError.Robots"
        rows.append((json.dumps(dict(id=i, url=url, status=0, error=error)), i))
    with closing(sqlite3.connect(folder / "frontier.db")) as db, db:
        db.execute("DROP INDEX queue_failed")
        db.execute("DROP TABLE frontier_counts")
        db.execute("UPDATE origins SET ready=0")
        db.executemany("UPDATE queue SET state=2,result=? WHERE id=?", rows)
        db.execute("UPDATE queue SET result='broken' WHERE id=1002")
    # An invalid tail rolls back the first retry, both migrations and its retraction.
    assert len(invoke("changes", folder=folder).splitlines()) == 100
    invoke("requeue", "--after-id", "1000", folder=folder, code=2)
    assert not invoke("changes", "--after", "1002", folder=folder)
    assert checked_status(folder, legacy=True)["failed"] == 1002
    with closing(sqlite3.connect(folder / "frontier.db")) as db, db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='queue_failed'").fetchone()
        assert db.execute("SELECT ready FROM origins").fetchone() == (0,)
        db.execute("UPDATE queue SET result=? WHERE id=?", rows[-1])
    page = call("requeue", folder=folder)
    assert page == dict(requeued=0, skipped_active=0, next_after_id=1000)
    page = call("requeue", "--after-id", str(page["next_after_id"]), folder=folder)
    assert page == dict(requeued=2, skipped_active=0, next_after_id=0)
    assert checked_status(folder) == dict(pending=2, leased=0, succeeded=0, failed=1000)
    updates = invoke("changes", "--after", "1000", folder=folder)
    assert [json.loads(row) for row in updates.splitlines()] == [
        dict(seq=1003, id=1001, result=None), dict(seq=1004, id=1002, result=None),
    ]


with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1",0),Site) as http:
    threading.Thread(target=http.serve_forever,daemon=True).start()
    origin = f"http://127.0.0.1:{http.server_port}"
    queue = Path(tmp)/"tasks"
    invoke("status",code=2)
    submitted = call("enqueue","--depth","1",data=origin+"/a\r\n"+origin+"/b\n"+origin+"/c/../a#fragment")
    assert submitted["submitted"] == 3
    assert call("status") == {"pending":2,"succeeded":0,"failed":0,"leased":0}
    invoke("enqueue",data=origin+"/good\nfile:///tmp/oops\n",code=2)
    assert checked_status(queue)["pending"] == 2
    # Keep the lease valid across two subprocess launches, even on a busy runner.
    old = call("claim","--jobs","2","--lease-ms","2000")
    assert len(old["items"]) == 2 and lease_jobs(2) is None
    assert call("status")["leased"] == 2
    time.sleep(max(0, old["expires"] / 1000 - time.time() + 0.02))
    invoke("execute",folder="-",data=json.dumps(old),code=2)
    claim = lease_jobs(2)
    assert claim["items"] == old["items"] and claim["ticket"] != old["ticket"]
    reply = run_claim(claim)
    invoke("complete",data=json.dumps({**reply,"lease":old}),code=2)
    assert call("status")["leased"] == 2
    assert "crawl_delay_ms" not in reply and "deferred" not in reply
    for change in ({"crawl_delay_ms": 1}, {"pages":reply["pages"][:1]},
                   {"pages":[reply["pages"][0],{**reply["pages"][1],"links":["https://else.invalid/"]}]}):
        invoke("complete",data=json.dumps({**reply,**change}),code=2)
        assert checked_status(queue)["succeeded"] == 0
    invoke("complete",data=json.dumps(reply))
    invoke("complete",data=json.dumps(reply),code=2)
    assert checked_status(queue)["pending"] == 2
    assert call("work","--delay-ms","0","--limit","1") == {"processed":1,"failed":0}
    assert call("work","--delay-ms","0") == {"processed":1,"failed":0}
    assert seen["/shared"] == 1 and not seen["/private"] and not seen["/deep"],seen
    rows = [json.loads(line) for line in invoke("export").splitlines()]
    assert [page["values"] for page in rows] == [["Page "+p] for p in ("/a","/b","/shared","/child")],rows
    assert lease_jobs(4) is None
    assert call("status") == {"pending":0,"succeeded":4,"failed":0,"leased":0}
    invoke("enqueue",data=origin+"/a\n"+origin+"/private\n"+origin+"/missing\n")
    assert call("work","--delay-ms","0","--retries","0",code=1) == {"processed":2,"failed":2}
    assert not seen["/private"]
    assert call("status")["failed"] == 2
    with sqlite3.connect(queue/"frontier.db") as db:
        assert db.execute("pragma integrity_check").fetchone()==("ok",)
        assert db.execute("SELECT count(*) FROM queue").fetchone()==(6,)
    queue = Path(tmp)/"pressure"
    invoke("enqueue",data="".join(origin+f"/article/{i}\n" for i in range(12)))
    for count in (1,2,3):
        entry = call("claim","--adaptive","--jobs","8")
        assert len(entry["items"])==count
        invoke("complete",data=json.dumps(run_claim(entry)))
    metric = Path(tmp)/"usage"
    metric.write_text("95\n")
    reduced = call("claim","--adaptive","--pressure",metric)
    assert len(reduced["items"]) == 1
    metric.write_text("101")
    invoke("claim","--adaptive","--pressure",metric,code=2)
    invoke("enqueue",data="https://second.invalid/path\n")
    assert lease_jobs(4)["origin"] == "https://second.invalid"
    assert lease_jobs(4) is None
    if os.name=="posix":
        queue.chmod(0o755)
        invoke("status",code=2)
        interrupt_second_lease(Path(tmp) / "second-lease")
        shared_worker(Path(tmp) / "shared-worker", origin)
        shared_worker(Path(tmp) / "replaced-worker", origin, replace=True)
        shared_worker(Path(tmp) / "rollback-worker", origin, rollback=True)
        pool_startup(Path(tmp) / "pool-startup", origin)
        slow_export(Path(tmp) / "slow-export")
        slow_export(Path(tmp) / "slow-changes", "changes")
    change_feed(Path(tmp) / "changes")
    kill_writer(Path(tmp) / "writer")
    kill_worker(Path(tmp) / "worker", origin)
    mixed_results(Path(tmp) / "mixed", origin)
    expired_delay(Path(tmp) / "late", origin)
    wait_for_same_origin(Path(tmp) / "same-origin", origin)
    fair_schedule(Path(tmp) / "fair")
    recover_while_waiting(Path(tmp) / "waiting", origin)
    redirects(Path(tmp) / "redirects", origin)
    contention(Path(tmp) / "concurrent")
    for action in ("enqueue", "claim", "complete"):
        upgrade(Path(tmp) / ("legacy-" + action), action)
    reply_limits(Path(tmp) / "reply-limits")
    robots_timeout(Path(tmp) / "robots-timeout")
    serial_lease(Path(tmp) / "serial-lease")
    retry_lease(Path(tmp))
    retry_hints(Path(tmp))
    retry_http(Path(tmp) / "retry-http")
    retry_leases(Path(tmp) / "retry-leases")
    retry_sparse(Path(tmp) / "retry-sparse")
    retry_pages(Path(tmp) / "retry-pages")
    http.shutdown()
print("Frontier passed canonicalization, deduplication, concurrent leases, recovery, limits and robots")
