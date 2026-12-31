"""Return abandoned claims and race a late completion without any live requests."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
import json
import os
import select
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

binary = Path(sys.argv[1]).resolve(strict=True)
seeds = "https://example.test/a\nhttps://example.test/b\n"


def run(action, *flags, data="", expected=(0,)):
    raw = data if isinstance(data, str) else json.dumps(data)
    proc = subprocess.run([binary, "frontier", action, queue, *flags], input=raw,
                          capture_output=True, text=True, timeout=15)
    assert proc.returncode in expected, (action, proc.returncode, proc.stderr)
    if proc.returncode:
        assert not proc.stdout and proc.stderr, (action, proc.stdout)
        return False
    if not proc.stdout:
        return True
    return json.loads(proc.stdout)


def reply(lease):
    return dict(lease=lease, elapsed_ms=300, delay_ms=0,
                pages=[dict(id=t["id"], url=t["url"], status=200, values=["ok"])
                       for t in lease["items"]])


def release_retry():
    run("enqueue", data="https://example.test/retry\n")
    lease = run("claim")
    failure = reply(lease)
    failure["pages"][0].update(status=0, error="CrawlError.Timeout", values=[])
    run("complete", data=failure)
    failed = run("changes")
    assert failed["result"]["error"] == "CrawlError.Timeout"
    assert run("requeue", "--delay-ms", "0")["requeued"] == 1
    removed = run("changes", "--after", str(failed["seq"]))
    assert removed["result"] is None and removed["id"] == failed["id"]
    retry = run("claim")
    assert run("release", "--delay-ms", "0", data=retry) == {"released": 1}
    # Releasing a retry leaves the robots refresh marker in place, but must
    # neither republish the failure nor advance the pending change cursor.
    with closing(sqlite3.connect(queue / "frontier.db")) as db:
        state, ticket, marker = db.execute("SELECT state,ticket,result FROM queue").fetchone()
        assert (state, ticket) == (0, 0) and json.loads(marker) == failed["result"]
    assert run("export") is True and run("changes") == removed
    assert run("changes", "--after", str(removed["seq"])) is True
    next_lease = run("claim")
    assert next_lease["items"] == retry["items"] and next_lease["ticket"] > retry["ticket"]
    run("complete", data=reply(next_lease))
    fresh = run("changes", "--after", str(removed["seq"]))
    assert fresh["seq"] == removed["seq"] + 1 and fresh["result"]["values"] == ["ok"]


def failed_output():
    run("enqueue", data=seeds)
    assert run("changes") is True
    for target in ("closed", "full"):
        if target == "closed":
            reader, writer = os.pipe()
            os.close(reader)
        else:
            writer = os.open("/dev/full", os.O_WRONLY)
        with os.fdopen(writer, "wb") as out:
            proc = subprocess.run([binary, "frontier", "claim", queue], stdout=out,
                                  stderr=subprocess.PIPE, timeout=5)
        assert proc.returncode == 2 and b"unissued claim released" in proc.stderr, proc.stderr
        assert run("status") == dict(pending=2, leased=0, succeeded=0, failed=0)
        assert run("changes") is True and run("export") is True
    retry = run("claim")
    assert retry["ticket"] == 3 and [item["url"] for item in retry["items"]] == seeds.splitlines()
    run("complete", data=reply(retry))


def interrupted_output(expire):
    # Keep the writer blocked mid-object while another process reads the queue.
    urls = [f"https://example.test/{i}/" + "x" * 6200 for i in range(16)]
    run("enqueue", data="\n".join(urls))
    args = [binary, "frontier", "claim", queue, "--jobs", "16", "--lease-ms",
            "1500" if expire else "600000"]
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, pipesize=4096) as writer:
        try:
            assert select.select([writer.stdout], [], [], 5)[0]
            assert os.read(writer.stdout.fileno(), 32).startswith(b"{")
            assert writer.poll() is None
            assert run("status")["leased"] == 16
            if expire:
                with closing(sqlite3.connect(queue / "frontier.db")) as db:
                    due, = db.execute("SELECT due FROM origins").fetchone()
                time.sleep(max(0, due / 1000 - time.time()) + 0.05)
                retry = run("claim", "--jobs", "1")
                assert retry["ticket"] == 2
        finally:
            writer.stdout.close()
        assert writer.wait(timeout=5) == 2
        assert (b"unissued claim released" in writer.stderr.read()) == (not expire)
    if expire:
        # An expired writer must never release its successor's lease.
        assert run("status")["leased"] == 1 and run("claim") is None
    else:
        assert run("status")["leased"] == 0
        retry = run("claim", "--jobs", "16")
        assert retry["ticket"] == 2 and [item["url"] for item in retry["items"]] == urls
    run("complete", data=reply(retry))


def ambiguous_output():
    # Size the prefix to exactly one pipe page. The closing brace and newline
    # must wait for room. A failure there is too late for an automatic release.
    import fcntl
    import termios

    size = os.sysconf("SC_PAGESIZE")
    if size > 8192:
        return
    seed = "https://example.test/a"
    run("enqueue", data=seed)
    sample = subprocess.check_output([binary, "frontier", "claim", queue], timeout=5)
    assert sample.endswith(b"}\n")
    # The receiver rejects the prefix alone but accepts JSON without an LF.
    run("release", data=sample[:-2].decode(), expected=(2,))
    assert run("release", "--delay-ms", "0", data=sample[:-1].decode()) == {"released": 1}
    run("complete", data=reply(run("claim")))
    run("enqueue", data=seed + "x" * (size + 2 - len(sample)))
    with subprocess.Popen([binary, "frontier", "claim", queue], pipesize=size,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as writer:
        try:
            assert select.select([writer.stdout], [], [], 5)[0]
            buffered = fcntl.ioctl(writer.stdout, termios.FIONREAD, bytes(4))
            assert int.from_bytes(buffered, sys.byteorder) == size
        finally:
            writer.stdout.close()
        assert writer.wait(timeout=5) == 2
        assert b"cannot finish writing claim" in writer.stderr.read()
    assert run("status") == dict(pending=1, leased=1, succeeded=1, failed=0)
    assert run("claim") is None


def expire_during_write_lock():
    import fcntl

    run("enqueue", data=seeds)
    lease = run("claim", "--lease-ms", "1500")
    with ThreadPoolExecutor(max_workers=1) as pool, closing(sqlite3.connect(queue / "frontier.db")) as db:
        db.execute("BEGIN IMMEDIATE")
        attempt = pool.submit(run, "release", data=lease, expected=(2,))
        # Wait for the child to pass the initial expiry check and take the
        # coordinator lock. Keep our SQLite writer until the lease has expired.
        with (queue / ".frontier.db.lock").open("rb") as guard:
            while True:
                assert not attempt.done() and time.time_ns() // 1_000_000 < lease["expires"]
                try:
                    fcntl.flock(guard, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except BlockingIOError:
                    break
                fcntl.flock(guard, fcntl.LOCK_UN)
                time.sleep(0.005)
        time.sleep(max(0, lease["expires"] / 1000 - time.time()) + 0.05)
        assert not attempt.done()
        db.rollback()
        assert attempt.result() is False
        assert db.execute("SELECT ticket,active,due FROM origins").fetchall() == [
            (lease["ticket"], len(lease["items"]), lease["expires"])]
        assert db.execute("SELECT DISTINCT ticket FROM queue").fetchall() == [(lease["ticket"],)]
    assert run("claim")["ticket"] > lease["ticket"]


with TemporaryDirectory() as folder:
    queue = Path(folder) / "rollback"
    run("enqueue", "--depth", "2", data=seeds)
    lease = run("claim", "--jobs", "2")
    before = run("status")
    assert before["leased"] == 2
    for key in ("ticket", "expires", "origin", "items", "id", "url", "remaining", "hops"):
        bad = deepcopy(lease)
        if key == "items":
            bad[key].pop()
        elif key == "origin":
            bad[key] = "https://other.test"
        elif key in ("ticket", "expires"):
            bad[key] += 1
        else:
            last = bad["items"][-1]
            if key == "url":
                last[key] += "b"
            else:
                last[key] = last.get(key, 0) + 1
        run("release", data=bad, expected=(2,))
        assert run("status") == before and run("claim") is None
    for raw in ("", "null", "{}", "[]", reply(lease)):
        run("release", data=raw, expected=(2,))
    for flag in ("--jobs", "--css", "--limit", "--adaptive", "--after"):
        run("release", flag, "1", data=lease, expected=(2,))
    run("release", "--delay-ms", "60001", data=lease, expected=(2,))
    assert run("release", "--delay-ms", "0", data=lease) == {"released": 2}
    assert run("status") == {**before, "leased": 0}
    run("complete", data=reply(lease), expected=(2,))
    run("release", data=lease, expected=(2,))
    current = run("claim")
    assert current["items"] == lease["items"] and current["ticket"] > lease["ticket"]
    run("release", data=lease, expected=(2,))
    run("complete", data=reply(lease), expected=(2,))
    run("complete", data=reply(current))
    assert run("status")["succeeded"] == 2

    queue = Path(folder) / "delay"
    run("enqueue", data=seeds + "https://other.test/c\n")
    first = run("claim")
    run("release", "--delay-ms", "60000", data=first)
    second = run("claim")
    assert first["origin"] != second["origin"]
    assert run("claim") is None

    queue = Path(folder) / "expired"
    run("enqueue", data=seeds)
    expired = run("claim", "--lease-ms", "100")
    time.sleep(0.15)
    run("release", data=expired, expected=(2,))
    assert run("claim")["ticket"] > expired["ticket"]

    queue = Path(folder) / "retry"
    release_retry()
    if sys.platform == "linux":
        queue = Path(folder) / "broken"
        failed_output()
        for expire in (False, True):
            queue = Path(folder) / f"interrupted-{expire}"
            interrupted_output(expire)
        queue = Path(folder) / "ambiguous"
        ambiguous_output()
        queue = Path(folder) / "locked"
        expire_during_write_lock()

    for i in range(6):
        queue = Path(folder) / f"race-{i}"
        run("enqueue", data=seeds)
        lease = run("claim")
        with ThreadPoolExecutor(max_workers=2) as pool:
            release = pool.submit(run, "release", "--delay-ms", "0", data=lease, expected=(0, 2))
            complete = pool.submit(run, "complete", data=reply(lease), expected=(0, 2))
            assert bool(release.result()) != bool(complete.result())
        if release.result():
            replacement = run("claim")
            assert replacement["ticket"] > lease["ticket"]
            run("complete", data=reply(replacement))
        assert run("status") == {"pending": 0, "leased": 0, "succeeded": 2, "failed": 0}

print("Abandoned claims, rollback, expiry, retry markers, changes, origin isolation and completion races passed")
