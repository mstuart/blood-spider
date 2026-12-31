"""Replay lost coordinator acknowledgments in disposable queues, without HTTP."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


binary = Path(sys.argv[1]).resolve(strict=True)
origin = "http://127.0.0.1:9099"
flag = "--idempotent"


def run(action, *args, data="", code=0):
    body = data if isinstance(data, str) else json.dumps(data)
    proc = subprocess.run([binary, "frontier", action, queue, *args], input=body.encode(),
                          capture_output=True, timeout=20)
    assert proc.returncode == code, (action, proc.returncode, proc.stderr)
    if code:
        assert proc.stderr and not proc.stdout
    else:
        assert not proc.stderr
        if proc.stdout:
            return json.loads(proc.stdout)


def reply(lease):
    pages = [dict(id=item["id"], url=item["url"], status=200) for item in lease["items"]]
    return dict(lease=lease, elapsed_ms=10, delay_ms=0, pages=pages)


def snapshot():
    with closing(sqlite3.connect(queue / "frontier.db")) as db:
        return list(db.iterdump())


def strict():
    run("enqueue", data=f"{origin}/a\n")
    before = run("claim")
    run("release", "--delay-ms", "0", data=before)
    run("complete", flag, data=reply(before), code=2)
    message = reply(run("claim"))
    run("complete", data=message)
    run("complete", data=message, code=2)
    run("complete", flag, data=message, code=2)
    assert not any("frontier_receipts" in row for row in snapshot())


def lost_ack():
    run("enqueue", "--depth", "1", data=f"{origin}/a\n{origin}/b\n")
    assert run("changes") is None
    message = reply(run("claim"))
    message["pages"][0]["links"] = [origin + "/child"]
    # Simulate an older coordinator without summary or receipt tables.
    with closing(sqlite3.connect(queue / "frontier.db")) as db, db:
        db.execute("DROP TABLE frontier_counts")
    before = snapshot()
    run("complete", flag, data=dict(message, pages=list(reversed(message["pages"]))), code=2)
    assert snapshot() == before
    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(run, "complete", flag, data=message) for _ in range(2)]
        assert [call.result() for call in calls] == [None, None]
    assert run("status") == dict(succeeded=2, failed=0, pending=1, leased=0)
    committed = snapshot()
    run("complete", flag, data=message)
    run("complete", data=message, code=2)
    for other in (json.dumps(message) + "\n", dict(message, elapsed_ms=9),
                  dict(message, delay_ms=1), dict(message, pages=[
                      dict(message["pages"][0], links=[]), message["pages"][1]])):
        run("complete", flag, data=other, code=2)
    assert snapshot() == committed
    assert run("changes", "--after", "2") is None
    child = reply(run("claim"))
    assert [page["url"] for page in child["pages"]] == [origin + "/child"]
    child["pages"][0]["links"] = []
    with closing(sqlite3.connect(queue / "frontier.db")) as db, db:
        # Fail the receipt write *after* updating the queue and change feed.
        db.execute("""CREATE TRIGGER fail_receipt BEFORE INSERT ON frontier_receipts
                      BEGIN SELECT RAISE(ABORT,'fixture'); END""")
    before = snapshot()
    run("complete", flag, data=child, code=2)
    assert snapshot() == before
    with closing(sqlite3.connect(queue / "frontier.db")) as db, db:
        db.execute("DROP TRIGGER fail_receipt")
    run("complete", flag, data=child)
    assert run("changes", "--after", "2")["seq"] == 3


def partial():
    run("enqueue", data=f"{origin}/a\n{origin}/limited\n{origin}/later\n")
    lease = run("claim", "--lease-ms", "4000")
    message = reply(lease)
    message["pages"].pop()
    message["pages"][1].update(status=429, error="CrawlError.Status { 0: 429 }")
    message.update(delay_ms=60000, deferred=1)
    run("complete", flag, data=message)
    committed = snapshot()
    run("complete", flag, data=message)
    assert snapshot() == committed and run("claim") is None
    # Advance only this fixture's cooldown. The deferred URL can finish on
    # a later ticket without invalidating the already committed prefix.
    with closing(sqlite3.connect(queue / "frontier.db")) as db, db:
        db.execute("UPDATE origins SET due=0")
    suffix = reply(run("claim"))
    assert suffix["lease"]["items"] == lease["items"][2:]
    run("complete", flag, data=message)
    run("complete", flag, data=suffix)
    time.sleep(max(0, lease["expires"] / 1000 - time.time() + 0.05))
    committed = snapshot()
    run("complete", flag, data=message)
    assert snapshot() == committed
    assert run("requeue", "--delay-ms", "0")["requeued"] == 1
    run("complete", flag, data=message, code=2)
    retry = reply(run("claim"))
    assert retry["lease"]["items"] == lease["items"][1:2]
    retry["pages"][0].update(status=0, error="CrawlError.Timeout")
    run("complete", flag, data=retry)
    run("complete", flag, data=message, code=2)
    assert run("requeue", "--delay-ms", "0")["requeued"] == 1
    final = reply(run("claim"))
    run("complete", flag, data=final)
    run("complete", flag, data=retry, code=2)
    run("complete", flag, data=final)
    assert run("status") == dict(succeeded=3, failed=0, pending=0, leased=0)
    with closing(sqlite3.connect(queue / "frontier.db")) as db:
        assert db.execute("SELECT count(*) FROM frontier_receipts").fetchone() == (3,)


with TemporaryDirectory() as folder:
    for scenario in (strict, lost_ack, partial):
        queue = Path(folder) / scenario.__name__
        scenario()

print("Frontier completion replay, rollback, expiry and deferred work checks passed")
