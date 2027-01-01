"""Check the sparse retry protocol with temporary SQLite files and no Spider build."""

from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run


def profile(path, indexed, migrated):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE queue(id INTEGER PRIMARY KEY, url TEXT UNIQUE, origin TEXT, remaining INTEGER,
                               hops INTEGER, state INTEGER, ticket INTEGER, result TEXT);
            CREATE INDEX pending ON queue(origin,state,id);
            CREATE TABLE origins(origin TEXT PRIMARY KEY, ready INTEGER, due INTEGER, ticket INTEGER,
                                 active INTEGER, width INTEGER);
            CREATE INDEX schedule ON origins(ready,due,origin);
            CREATE TABLE frontier_counts(id INTEGER PRIMARY KEY,pending INTEGER,succeeded INTEGER,failed INTEGER);
        """)
        db.execute("INSERT INTO origins VALUES(?,0,?,1,0,1)", (run.ORIGIN, run.DUE))
        db.execute("INSERT INTO frontier_counts VALUES(1,0,?,3)", (run.ROWS - 3,))
        db.executemany("INSERT INTO queue VALUES(?,?,?,?,?,?,?,?)", run.tasks(False))
        if migrated:
            db.execute(run.INDEX)
    return run.profile(path, indexed, run.digest(run.tasks(True)))


class RetryTests(unittest.TestCase):
    def test_pairs(self):
        trials = list(run.schedule())
        self.assertEqual((run.ROWS, run.PAIRS, len(trials)), (49152, 8, 32))
        for first, second in zip(trials[::2], trials[1::2]):
            self.assertEqual(first[:2], second[:2])
            self.assertNotEqual(first[2], second[2])
        for mode in run.MODES:
            for case in run.CASES:
                self.assertEqual(sum(t[1:] == (mode, case) for t in trials[::2]), 4)

    @patch.object(run, "ROWS", 128)
    def test_replay_and_verify(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sql = dict(before=profile(root / "old", False, False),
                       after=profile(root / "new", True, True),
                       migration=profile(root / "first", True, False))
            with closing(sqlite3.connect(root / "new")) as db:
                db.execute("UPDATE origins SET active=1")
                with self.assertRaisesRegex(ValueError, "origin"):
                    run.state(db, True, True)
        old, new, first = [p["vm_steps"] for p in sql.values()]
        for query in ("batch", "lookahead"):
            self.assertLess(new[query], old[query])
        self.assertGreater(first["index"], new["index"])

        trials = [dict(pair=p, mode=m, case=c, wall_ns=2000 if c == "before" else 1000,
                       reply=dict(requeued=1, skipped_active=0, next_after_id=64),
                       queue_sha256=run.digest(run.tasks(True))) for p, m, c in run.schedule()]
        report = dict(config=run.config(), binaries_sha256=dict(before="ab" * 32, after="cd" * 32),
                      host=dict(platform="test", python="3", sqlite=sqlite3.sqlite_version),
                      versions=dict(before="old", after="new"), db_bytes=dict(before=65536, after=69632),
                      sql=sql, trials=trials, summary=run.summarize(trials))
        run.verify(report)
        row = trials[0]
        summary = report["summary"]["steady"]
        self.assertEqual(summary["paired_before_over_after"], 2)
        for obj, key, value in (
            (row, "pair", 2), (row, "wall_ns", 0), (row, "wall_ns", float("nan")),
            (row, "queue_sha256", "ab" * 32), (row["reply"], "next_after_id", 0),
            (row["reply"], "requeued", True), (report["db_bytes"], "after", 0),
            (old, "batch", 1), (first, "index", 0), (new, "success", -1),
            (sql["after"]["plans"], "lookahead", ["SCAN queue"]),
            (report["binaries_sha256"], "after", "ab" * 32), (summary, "after_wins", 4),
        ):
            with self.subTest(key=key), patch.dict(obj, {key: value}), self.assertRaises(ValueError):
                run.verify(report)


if __name__ == "__main__":
    unittest.main()
