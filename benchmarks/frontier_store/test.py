"""Exercise the report and storage checks without running the worker or a server."""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from benchmarks.frontier_store import run


def report():
    origin = "https://127.0.0.1:8765"
    digest = sha256(b"".join(run.fixture.expected_export(origin, run.PAGES))).hexdigest()

    def sample(pair, jobs, case):
        leases = run.PAGES // jobs
        row = dict(pair=pair, jobs=jobs, case=case, journal="wal", tls_accepts=jobs,
                   robots=leases, succeeded=run.PAGES, export_sha256=digest)
        if pair:
            row.update(wall_ns=2000000 if case == "before" else 1000000,
                       robots_to_last_get_ns=500000, user_us=400, system_us=100,
                       rss_kib=9000 if case == "before" else 12000, launcher_kib=7000)
        else:
            row.update(helper_starts=1, db_opens=1, wal_syncs=2 * leases, db_syncs=1)
        return row

    preflight = [sample(*entry) for entry in run.preflights()]
    trials = [sample(*entry) for entry in run.fixture.schedule()]
    return dict(config=run.config(), origin=origin, versions=dict(before="old", after="new"),
                binaries_sha256=dict(before="ab" * 32, after="cd" * 32, pool="ef" * 32),
                quota_hits=0, preflight=preflight, trials=trials, summary=run.summarize(trials))


class StoreTests(unittest.TestCase):
    def test_design(self):
        self.assertEqual((run.PAGES, run.JOBS, run.fixture.PAIRS), (1024, (4, 16), 8))
        trials = list(run.fixture.schedule())
        self.assertEqual(len(trials), 32)
        for jobs in run.JOBS:
            first = [case for _, width, case in trials[::2] if width == jobs]
            self.assertEqual(sorted(first), sorted(list(run.CASES) * 4))
            self.assertEqual(sum(width == jobs for _, width, _ in trials[::4]), 4)
        for a, b in zip(trials[::2], trials[1::2], strict=True):
            self.assertEqual(a[:2], b[:2])
            self.assertNotEqual(a[2], b[2])

    def test_sync_paths_and_errors(self):
        db = Path("/tmp/sample queue/frontier.db")
        trace = (f'openat(AT_FDCWD, "queue/frontier.db", O_RDWR|O_CLOEXEC) = 3<{db}>\n'
                 f'openat(AT_FDCWD, "queue/frontier.db", O_RDONLY) = 4<{db}>\n'
                 f'openat(AT_FDCWD, "queue/frontier.db-wal", O_RDWR) = 9<{db}-wal>\n'
                 f"fsync(9<{db}-wal>)  = 0\nfdatasync(9<{db}-wal>) = 0\n"
                 f"fsync(3<{db}>) = 0\nfsync(6<{db.parent}>) = 0\n"
                 "fdatasync(3</another/frontier.db>) = 0\n")
        self.assertEqual(run.storage_counts(trace, db), dict(db_opens=1, db_syncs=1, wal_syncs=2))
        with self.assertRaises(ValueError):
            run.storage_counts(trace + f"fsync(9<{db}-wal>) = -1 EIO", db)

    def test_journal_must_already_be_wal(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "frontier.db"
            with closing(sqlite3.connect(path)) as db:
                db.execute("PRAGMA journal_mode=DELETE")
                db.execute("CREATE TABLE tasks(id INTEGER)")
            with self.assertRaises(ValueError):
                run.journal(path)
            with closing(sqlite3.connect(path)) as db:
                db.execute("PRAGMA journal_mode=WAL")
            run.journal(path)

    @patch.object(run, "PAGES", 32)
    def test_verify(self):
        data = report()
        run.verify(data)
        old, new = data["preflight"][:2]
        timed = data["trials"][0]
        summary = data["summary"]["16"]
        self.assertEqual(summary["wall_ms"]["after_wins"], 8)
        self.assertEqual(summary["cpu_ms"]["after_wins"], 0)
        self.assertEqual(summary["rss_kib"]["paired_before_over_after"], 0.75)
        for row, key, value in (
            (old, "helper_starts", 8), (new, "helper_starts", 0),
            (old, "db_opens", 0), (old, "wal_syncs", 15), (new, "db_syncs", 0),
            (old, "tls_accepts", 32), (timed, "tls_accepts", 1), (timed, "journal", "delete"),
            (timed, "export_sha256", "ab" * 32), (timed, "pair", 2), (timed, "robots", 1),
            (timed, "wall_ns", 1), (timed, "system_us", -1), (timed, "rss_kib", 0),
            (timed, "rss_kib", float("nan")), (summary["rss_kib"], "after_wins", 8),
            (data["binaries_sha256"], "after", "ab" * 32), (data["config"], "pairs", 2),
        ):
            with self.subTest(key=key), patch.dict(row, {key: value}), self.assertRaises(ValueError):
                run.verify(data)


if __name__ == "__main__":
    unittest.main()
