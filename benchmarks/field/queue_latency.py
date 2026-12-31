"""Compare two builds on completed-origin retries and large-queue status. No HTTP."""

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from statistics import median
import subprocess
import tempfile
import time


def cli(binary, folder, action, *, data=None, source=None):
    start = time.perf_counter_ns()
    output = subprocess.run([binary, "frontier", action, folder], input=data, stdin=source,
                            stdout=subprocess.PIPE, timeout=450, check=True).stdout
    elapsed = time.perf_counter_ns() - start
    return (json.loads(output) if output else None), elapsed


def completed_queue(binary, folder, urls):
    """One real claim and one synthetic worker reply for each distinct origin."""
    submitted, _ = cli(binary, folder, "enqueue", data="".join(url + "\n" for url in urls).encode())
    assert submitted == {"submitted": len(urls)}
    remaining = set(urls)
    for _ in urls:
        lease, _ = cli(binary, folder, "claim")
        item, = lease["items"]
        remaining.remove(item["url"])
        page = dict(id=item["id"], url=item["url"], status=200)
        result = dict(lease=lease, elapsed_ms=1, delay_ms=0, pages=[page])
        cli(binary, folder, "complete", data=json.dumps(result).encode())
    assert not remaining
    assert cli(binary, folder, "status")[0] == dict(pending=0, succeeded=len(urls), failed=0, leased=0)


def inspect_queue(folder, state, count):
    # Outside the timers. In particular, observe ready flags before claim can clear them.
    with closing(sqlite3.connect((folder / "frontier.db").as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
        assert db.execute("SELECT state,count(*) FROM queue GROUP BY state").fetchall() == [(state, count)]
        return db.execute("SELECT count(*) FROM origins WHERE ready=1").fetchone()[0]


def measure(binary, root, duplicates, origins, urls):
    done = root / "completed"
    submitted, duplicate_ns = cli(binary, done, "enqueue", data=duplicates)
    assert submitted == {"submitted": origins}
    ready = inspect_queue(done, 1, origins)
    lease, empty_claim_ns = cli(binary, done, "claim")
    assert lease is None
    status, completed_status_ns = cli(binary, done, "status")
    assert status == dict(pending=0, succeeded=origins, failed=0, leased=0)
    status, pending_status_ns = cli(binary, root / "pending", "status")
    assert status == dict(pending=urls, succeeded=0, failed=0, leased=0)
    return dict(ready_after_duplicates=ready, duplicate_ns=duplicate_ns, empty_claim_ns=empty_claim_ns,
                completed_status_ns=completed_status_ns, pending_status_ns=pending_status_ns)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--spider", required=True, type=Path)
    parser.add_argument("--origins", type=int, default=1000, help="one completed URL per origin")
    parser.add_argument("--urls", type=int, default=50_000, help="pending URLs across 100 origins")
    parser.add_argument("--rounds", type=int, default=7)
    args = parser.parse_args()
    if not 1 <= args.origins <= 10_000 or not 100 <= args.urls <= 1_000_000 or not 3 <= args.rounds <= 20:
        parser.error("choose 1–10,000 origins, 100–1,000,000 URLs and 3–20 rounds")

    binaries = {"old": args.baseline.resolve(strict=True), "current": args.spider.resolve(strict=True)}
    urls = [f"https://done-{i}.invalid/page" for i in range(args.origins)]
    duplicates = "".join(url + "#again\n" for url in urls).encode()
    builds, trials = {}, []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        seeds = root / "seeds"
        with seeds.open("w", encoding="ascii") as source:
            for i in range(args.urls):
                source.write(f"https://s{i % 100}.invalid/p/{i}\n")
        for build, binary in binaries.items():
            folder = root / build
            folder.mkdir()
            completed_queue(binary, folder / "completed", urls)
            assert inspect_queue(folder / "completed", 1, args.origins) == 0
            with seeds.open("rb") as source:
                submitted, load_ns = cli(binary, folder / "pending", "enqueue", source=source)
            assert submitted == {"submitted": args.urls}
            assert inspect_queue(folder / "pending", 0, args.urls) == 100
            builds[build] = dict(version=subprocess.check_output([binary, "--version"], text=True).strip(),
                                 sha256=hashlib.sha256(binary.read_bytes()).hexdigest(), load_ns=load_ns)

        for index in range(args.rounds):
            for build in (binaries if index % 2 == 0 else reversed(binaries)):
                sample = measure(binaries[build], root / build, duplicates, args.origins, args.urls)
                trials.append(dict(build=build, round=index + 1, **sample))

    for build, info in builds.items():
        info["median_ns"] = {
            key[:-3]: median(row[key] for row in trials if row["build"] == build)
            for key in trials[0] if key.endswith("_ns")
        }
    print(json.dumps(dict(completed_origins=args.origins, pending_origins=100, pending_urls=args.urls,
                          rounds=args.rounds, builds=builds, trials=trials), indent=2))


if __name__ == "__main__":
    main()
