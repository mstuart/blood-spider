"""Exercise a real on-disk queue with local HTTP and process boundaries."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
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


def contention(folder):
    # All origins are distinct, so no successful claim can block another one.
    urls = [f"https://site-{i}.invalid/test" for i in range(24)]
    def submit(url):
        invoke("enqueue", folder=folder, data=url+"\n"+url+"#fragment\n")

    with ThreadPoolExecutor(max_workers=len(urls)) as pool:
        list(pool.map(submit, urls))
    assert call("status", folder=folder)["pending"] == len(urls)

    def together(operation, items):
        workers = len(items) + 8
        barrier = threading.Barrier(workers, timeout=10)

        def run(i):
            barrier.wait()
            if i < len(items):
                return operation(items[i])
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
    assert call("status", folder=folder) == {
        "pending": 0, "leased": 0, "succeeded": len(urls), "failed": 0,
    }
    rows = [json.loads(line) for line in invoke("export", folder=folder).splitlines()]
    assert sorted(row["values"] for row in rows) == sorted([url] for url in urls), rows
    assert [row["id"] for row in rows] == list(range(1, len(urls)+1))


def kill_worker(folder, origin):
    # Synchronize on a real in-flight HTTP request, not process startup time.
    invoke("enqueue", folder=folder, data=f"{origin}/slow\n{origin}/other\n")
    with subprocess.Popen(
        [binary, "frontier", "work", folder, "--jobs", "2", "--delay-ms", "0", "--lease-ms", "1200"],
        env=local_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ) as worker:
        try:
            assert started.wait(timeout=5), "worker never requested a page"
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
    assert call("status", folder=folder)["pending"] == 8192
    invoke("enqueue", folder=folder, data=seeds)
    assert call("status", folder=folder)["pending"] == 12288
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
    assert call("status", folder=folder) == {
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


def expired_delay(folder, origin):
    invoke("enqueue", folder=folder, data=origin + "/late\n")
    invoke("work", "--lease-ms", "100", "--delay-ms", "350", folder=folder, code=2)
    assert not seen["/late"], seen
    assert call("status", folder=folder)["pending"] == 1
    assert not invoke("export", folder=folder)


with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1",0),Site) as http:
    threading.Thread(target=http.serve_forever,daemon=True).start()
    origin = f"http://127.0.0.1:{http.server_port}"
    queue = Path(tmp)/"tasks"
    invoke("status",code=2)
    submitted = call("enqueue","--depth","1",data=origin+"/a\r\n"+origin+"/b\n"+origin+"/c/../a#fragment")
    assert submitted["submitted"] == 3
    assert call("status") == {"pending":2,"succeeded":0,"failed":0,"leased":0}
    invoke("enqueue",data=origin+"/good\nfile:///tmp/oops\n",code=2)
    assert call("status")["pending"] == 2
    old = call("claim","--jobs","2","--lease-ms","300")
    assert len(old["items"]) == 2 and lease_jobs(2) is None
    assert call("status")["leased"] == 2
    time.sleep(.32)
    invoke("execute",folder="-",data=json.dumps(old),code=2)
    claim = lease_jobs(2)
    assert claim["items"] == old["items"] and claim["ticket"] != old["ticket"]
    reply = run_claim(claim)
    invoke("complete",data=json.dumps({**reply,"lease":old}),code=2)
    assert call("status")["leased"] == 2
    for change in ({"pages":reply["pages"][:1]},
                   {"pages":[reply["pages"][0],{**reply["pages"][1],"links":["https://else.invalid/"]}]}):
        invoke("complete",data=json.dumps({**reply,**change}),code=2)
        assert call("status")["succeeded"] == 0
    invoke("complete",data=json.dumps(reply))
    invoke("complete",data=json.dumps(reply),code=2)
    assert call("status")["pending"] == 2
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
    kill_writer(Path(tmp) / "writer")
    kill_worker(Path(tmp) / "worker", origin)
    mixed_results(Path(tmp) / "mixed", origin)
    expired_delay(Path(tmp) / "late", origin)
    redirects(Path(tmp) / "redirects", origin)
    contention(Path(tmp) / "concurrent")
    http.shutdown()
print("Frontier passed canonicalization, deduplication, concurrent leases, recovery, limits and robots")
