"""Count bytes for one late task, then compare the reconstructed mirror with a full export."""

from argparse import ArgumentParser
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile


ORIGIN = "https://poll.invalid"
ARCHIVE = Path(__file__).with_name("results.json")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def encode(value):
    return json.dumps(value, separators=(",", ":")).encode()


def page(i):
    return dict(id=i, url=f"{ORIGIN}/{i}", status=200, error="", redirect="", values=["price $10.00"], links=[])


def expected(n):
    snapshot = b"".join(encode(page(i)) + b"\n" for i in range(1, n+2))
    change = encode(dict(seq=n+1, id=1, result=page(1))) + b"\n"
    return dict(completed_before=n, late_id=1, export_bytes=len(snapshot), changes_bytes=len(change),
                export_sha256=hashlib.sha256(snapshot).hexdigest(), changes_sha256=hashlib.sha256(change).hexdigest())


def replay(binary, n, folder):
    def call(action, *args, data=b""):
        return subprocess.check_output([binary, "frontier", action, folder, *map(str, args)],
                                       input=data, timeout=60)

    call("enqueue", data=b"".join(f"{ORIGIN}/{i}\n".encode() for i in range(1, n+2)))
    path = folder / "frontier.db"
    with closing(sqlite3.connect(path)) as db, db:
        # Only touch this temporary fixture. Leave task one pending so its
        # completion sorts before all previously exported task IDs.
        db.executemany("UPDATE queue SET state=1,result=? WHERE id=?",
                       ((encode(page(i)).decode(), i) for i in range(2, n+2)))
        db.execute("UPDATE frontier_counts SET pending=1,succeeded=?", (n,))
    initial = path.stat().st_size
    after = 0
    mirror = {}
    while True:
        data = call("changes", "--after", after, "--limit", 1000)
        if not data:
            break
        for event in map(json.loads, data.splitlines()):
            after += 1
            require(event == dict(seq=after, id=after+1, result=page(after+1)), "initial import differs")
            mirror[event["id"]] = event["result"]
    require(after == n, "lost initial result")
    growth = path.stat().st_size - initial
    lease = json.loads(call("claim"))
    require([item["id"] for item in lease["items"]] == [1], "wrong late task")
    call("complete", data=encode(dict(lease=lease, pages=[page(1)], elapsed_ms=1, delay_ms=0)))
    delta = call("changes", "--after", after)
    require(delta == call("changes", "--after", after), "rereading the saved cursor changed the result")
    event = json.loads(delta)
    require(event == dict(seq=n+1, id=1, result=page(1)), "lost late completion")
    mirror[event["id"]] = event["result"]
    require(call("changes", "--after", event["seq"]) == b"", "unexpected extra change")
    snapshot = call("export")
    require(snapshot == b"".join(encode(mirror[i]) + b"\n" for i in sorted(mirror)), "mirror differs")
    return dict(completed_before=n, late_id=1, export_bytes=len(snapshot), changes_bytes=len(delta),
                export_sha256=hashlib.sha256(snapshot).hexdigest(), changes_sha256=hashlib.sha256(delta).hexdigest(),
                index_growth_bytes=growth)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--spider", type=Path)
    actions.add_argument("--verify", action="store_true")
    parser.add_argument("--size", type=int, choices=(100, 25000), default=25000)
    args = parser.parse_args()
    if args.verify:
        report = json.loads(ARCHIVE.read_text())
        require(args.size == 25000, "use the default size for the archive")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            report = replay(args.spider.resolve(strict=True), args.size, Path(tmp))
    growth = report["index_growth_bytes"]
    require(type(growth) is int and growth >= 0, "invalid size observation")
    require(report == dict(**expected(args.size), index_growth_bytes=growth), "unexpected result bytes")
    print(json.dumps(report, indent=2))
