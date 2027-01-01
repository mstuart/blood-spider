#!/usr/bin/env python3
"""Compare two local Spider builds on sparse frontier retries, without network access."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
import shutil
import sqlite3
from statistics import median
import subprocess
import tempfile
from time import perf_counter_ns

ROWS, PAIRS = 49152, 8
CASES = ("before", "after")
MODES = ("steady", "legacy")
ORIGIN = "https://q.invalid"
DUE = 4102444800000  # Existing cooldown wins over the CLI clock, even after a retry.
INDEX = "CREATE INDEX IF NOT EXISTS queue_failed ON queue(id) WHERE state=2"
HINT = " INDEXED BY queue_failed"
BATCH = f"SELECT id,url,origin,result FROM queue{HINT} WHERE state=2 AND id>? ORDER BY id LIMIT 16"
MORE = f"SELECT id FROM queue{HINT} WHERE state=2 AND id>? LIMIT 1"
READY = ("UPDATE origins SET ready=1,active=0,due=CASE WHEN due>? THEN due ELSE ? END "
         "WHERE origin=? AND (active=0 OR due<=?)")
RETRY = "UPDATE queue SET state=0,ticket=0 WHERE id=? AND state=2"
COUNTS = "UPDATE frontier_counts SET pending=pending+?,failed=failed-? WHERE id=1 AND failed>=?"
EXISTS = "SELECT name FROM sqlite_master WHERE type='table' AND name='frontier_counts'"
COMPLETE = ("UPDATE queue SET state=?,result=? WHERE id=? AND state=0 AND ticket=? "
            "AND url=? AND remaining=? AND hops=?")


def check(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: expected {str(expected)[:200]}, got {str(actual)[:200]}")


def config():
    src = Path(__file__).resolve().parents[2] / "src"
    for name, statements in (("frontier_retry", (INDEX, BATCH, MORE, READY, RETRY, COUNTS)),
                             ("frontier_store", (EXISTS, COMPLETE))):
        source = (src / (name + ".blood")).read_text()
        for sql in statements:
            if f'"{sql}"' not in source:
                raise ValueError(f"{name} SQL changed: {sql}")
    return dict(rows=ROWS, pairs=PAIRS, limit=1, failures=failures(),
                runner_sha256=sha256(Path(__file__).read_bytes()).hexdigest())


def failures():
    return [ROWS // 4, ROWS // 2, 3 * ROWS // 4]


def tasks(requeued):
    errors = dict(zip(failures(), ("CrawlError.Robots", "CrawlError.Timeout", "CrawlError.Transport")))
    for i in range(1, ROWS + 1):
        url = f"{ORIGIN}/{i}"
        error = errors.get(i, "")
        result = json.dumps(dict(id=i, url=url, status=0 if error else 200, error=error),
                            separators=(",", ":"))
        pending = requeued and i == ROWS // 2
        yield i, url, ORIGIN, 0, 0, 0 if pending else (2 if error else 1), 0 if pending else 1, result


def digest(rows):
    h = sha256()
    for row in rows:
        h.update(repr(row).encode() + b"\n")
    return h.hexdigest()


def cli(binary, folder, action, *flags, data=b""):
    start = perf_counter_ns()
    proc = subprocess.run([binary, "frontier", action, folder, *flags],
                          input=data, capture_output=True, timeout=30)
    elapsed = perf_counter_ns() - start
    if proc.returncode or proc.stderr:
        raise RuntimeError(f"{action} exited {proc.returncode}: {proc.stderr[:500]!r}")
    return json.loads(proc.stdout), elapsed


def state(db, indexed, requeued):
    check(db.execute("PRAGMA journal_mode").fetchone(), ("wal",), "journal mode")
    index = db.execute("SELECT sql FROM sqlite_master WHERE name='queue_failed'").fetchall()
    check(index, [(INDEX.replace(" IF NOT EXISTS", ""),)] if indexed else [], "failure index")
    check(db.execute("SELECT * FROM origins").fetchall(),
          [(ORIGIN, int(requeued), DUE, 1, 0, 1)], "origin")
    check(db.execute("SELECT * FROM frontier_counts").fetchall(),
          [(1, int(requeued), ROWS - 3, 3 - int(requeued))], "counts")
    return digest(db.execute("SELECT * FROM queue ORDER BY id"))


def prepare(root, binaries):
    # Both snapshots start with the same 0.50-style WAL database, including counters.
    paths = {case: root / case / "frontier.db" for case in CASES}
    old, new = paths.values()
    check(cli(binaries["before"], old.parent, "enqueue", data=f"{ORIGIN}/1\n".encode())[0],
          dict(submitted=1), "enqueue")
    with closing(sqlite3.connect(old)) as db, db:
        db.execute("DELETE FROM queue")
        db.executemany("INSERT INTO queue VALUES(?,?,?,?,?,?,?,?)", tasks(False))
        db.execute("UPDATE origins SET ready=0,due=?,ticket=1", (DUE,))
        db.execute("UPDATE frontier_counts SET pending=0,succeeded=?,failed=3", (ROWS - 3,))
    new.parent.mkdir(mode=0o700)
    shutil.copyfile(old, new)
    check(cli(binaries["after"], new.parent, "requeue", "--after-id", str(ROWS))[0],
          dict(requeued=0, skipped_active=0, next_after_id=0), "index setup")
    initial = digest(tasks(False))
    for case, path in paths.items():
        with closing(sqlite3.connect(path)) as db:
            check(state(db, case == "after", False), initial, "initial queue")
    return paths


def profile(path, indexed, expected):
    # Replay one complete limit=1 SQL transaction on a disposable copy. These
    # are Python SQLite VM steps, independent of timings and Spider's SQLite.
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        steps, plans = {}, {}

        def execute(name, sql, args=()):
            if name in ("batch", "lookahead"):
                if not indexed:
                    sql = sql.replace(HINT, "")
                plans[name] = [r[3] for r in db.execute("EXPLAIN QUERY PLAN " + sql, args)]
            steps[name] = 0

            def tick():
                steps[name] += 1
                return 0

            db.set_progress_handler(tick, 1)
            try:
                return db.execute(sql, args).fetchall()
            finally:
                db.set_progress_handler(None, 0)

        execute("begin", "BEGIN IMMEDIATE")
        check(execute("counts", EXISTS), [("frontier_counts",)], "counter lookup")
        if indexed:
            execute("index", INDEX)
        check([r[0] for r in execute("batch", BATCH, (0,))], failures(), "batch")
        execute("origin", READY, (1000, 1000, ORIGIN, 0))
        execute("retry", RETRY, (ROWS // 2,))
        check(execute("lookahead", MORE, (ROWS // 2,)), [(3 * ROWS // 4,)], "lookahead")
        execute("update_counts", COUNTS, (1, 1, 1))
        execute("commit", "COMMIT")
        check(state(db, indexed, True), expected, "SQL replay")
        transaction = sum(steps.values())

        # Isolate the queue UPDATE from commit_work, including index maintenance.
        # The same pending row and ticket are restored before each measurement.
        for name, target in (("success", 1), ("failure", 2)):
            db.execute("BEGIN")
            db.execute("UPDATE queue SET state=0,result=NULL WHERE id=1")
            payload = json.dumps(dict(id=1, url=ORIGIN + "/1", status=200 if target == 1 else 0,
                                      error="" if target == 1 else "CrawlError.Timeout"))
            execute(name, COMPLETE, (target, payload, 1, 1, ORIGIN + "/1", 0, 0))
            check(db.execute("SELECT state FROM queue WHERE id=1").fetchone(), (target,), name)
            db.rollback()
    return dict(plans=plans, vm_steps=steps, transaction_steps=transaction)


def schedule():
    # Counterbalance which mode goes first and which build goes first within a pair.
    for i in range(PAIRS):
        for mode in MODES if i % 2 == 0 else reversed(MODES):
            for case in CASES if i % 4 < 2 else reversed(CASES):
                yield i + 1, mode, case


def summarize(trials):
    result = {}
    for mode in MODES:
        old, new = ([t["wall_ns"] for t in trials if t["mode"] == mode and t["case"] == case]
                    for case in CASES)
        ratios = [a / b for a, b in zip(old, new, strict=True)]
        result[mode] = dict(before_ms=round(median(old) / 1e6, 4), after_ms=round(median(new) / 1e6, 4),
                            paired_before_over_after=round(median(ratios), 4),
                            after_wins=sum(x > 1 for x in ratios))
    return result


def verify(report):
    check(report["config"], config(), "protocol")
    for field in ("platform", "python", "sqlite"):
        if not report["host"][field].strip():
            raise ValueError(f"missing host {field}")
    for case in CASES:
        if not re.fullmatch("[a-f0-9]{64}", report["binaries_sha256"][case]) or not report["versions"][case].strip():
            raise ValueError(f"missing {case} binary identity")
        if type(report["db_bytes"][case]) is not int or report["db_bytes"][case] <= 0:
            raise ValueError(f"invalid {case} database size")
    if report["binaries_sha256"]["before"] == report["binaries_sha256"]["after"]:
        raise ValueError("supply different builds")
    for name in ("before", "after", "migration"):
        profile = report["sql"][name]
        for query in ("batch", "lookahead"):
            plan = " ".join(profile["plans"][query])
            if not plan or ("queue_failed" in plan) != (name != "before"):
                raise ValueError(f"unexpected {name} plan: {plan}")
            if name != "before" and "SEARCH" not in plan:
                raise ValueError(f"missing indexed search: {plan}")
        steps = profile["vm_steps"]
        keys = {"begin", "counts", "batch", "origin", "retry", "lookahead", "update_counts",
                "commit", "success", "failure"}
        if name != "before":
            keys.add("index")
        check(set(steps), keys, "SQL steps")
        if any(type(n) is not int or n <= 0 for n in steps.values()):
            raise ValueError("invalid SQLite VM steps")
        check(profile["transaction_steps"], sum(steps[k] for k in keys - {"success", "failure"}),
              "transaction steps")
    trials = report["trials"]
    check([(t["pair"], t["mode"], t["case"]) for t in trials], list(schedule()), "trial order")
    expected = digest(tasks(True))
    for t in trials:
        if type(t["wall_ns"]) is not int or t["wall_ns"] <= 0:
            raise ValueError("invalid wall time")
        if any(type(n) is not int for n in t["reply"].values()):
            raise ValueError("expected integer requeue fields")
        check(t["reply"], dict(requeued=1, skipped_active=0, next_after_id=ROWS // 2), "requeue")
        check(t["queue_sha256"], expected, "queue")
    check(report["summary"], summarize(trials), "summary")


def run(binaries):
    def hashes():
        return {k: sha256(path.read_bytes()).hexdigest() for k, path in binaries.items()}

    files = hashes()
    versions = {k: subprocess.check_output([p, "--version"], text=True, timeout=10).strip()
                for k, p in binaries.items()}
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        paths = prepare(root, binaries)
        sizes = {k: p.stat().st_size for k, p in paths.items()}
        expected = digest(tasks(True))

        def snapshot(case):
            # Close all connections before copying a checkpointed WAL database.
            return shutil.copyfile(paths[case], root / "frontier.db")

        sql = {case: profile(snapshot(case), case == "after", expected) for case in CASES}
        sql["migration"] = profile(snapshot("before"), True, expected)
        trials = []
        for pair, mode, case in schedule():
            path = snapshot(case if mode == "steady" else "before")
            reply, wall_ns = cli(binaries[case], root, "requeue", "--limit", "1")
            with closing(sqlite3.connect(path)) as db:
                queue = state(db, case == "after", True)
            check(queue, expected, "queue")
            trials.append(dict(pair=pair, mode=mode, case=case, wall_ns=wall_ns, reply=reply,
                               queue_sha256=queue))
    check(hashes(), files, "executables changed during run")
    return dict(config=config(), binaries_sha256=files, versions=versions,
                host=dict(platform=platform.platform(), python=platform.python_version(),
                          sqlite=sqlite3.sqlite_version), db_bytes=sizes, sql=sql,
                trials=trials, summary=summarize(trials))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--run", type=Path, metavar="REPORT", help="write a new JSON report")
    action.add_argument("--verify", type=Path, metavar="REPORT", help="check a report without binaries")
    action.add_argument("--smoke", action="store_true", help="tiny comparison without saving a report")
    for case in CASES:
        parser.add_argument("--" + case, type=Path, metavar="SPIDER")
    args = parser.parse_args()
    if args.verify:
        report = json.loads(args.verify.read_text())
    else:
        if not args.before or not args.after or args.before.samefile(args.after):
            parser.error("supply distinct --before and --after Spider binaries")
        if args.run and args.run.exists():
            parser.error("choose a new report path")
        if args.smoke:
            global ROWS, PAIRS
            ROWS, PAIRS = 128, 1
        report = run({case: getattr(args, case).resolve(strict=True) for case in CASES})
    verify(report)
    if args.run:
        with args.run.open("x") as output:
            json.dump(report, output, indent=2)
            output.write("\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
