"""Offline schedule, measurement and verification checks using synthetic trials."""

import copy
import io
import os
import signal
import sys
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clock_child
import schedule as s


def trial(profile, expected, i, block, case):
    monitored = block == "monitored"
    count = s.PROFILES[profile][0]
    spans = []
    at = 2_000_000
    if profile in s.DELAYED:
        for delay in s.tail.delays(i, profile):
            end = at + delay * 1_000_000
            spans.append([at, end])
            at = end
    return {
        "round": i,
        "block": block,
        "case": case,
        "output_sha256": expected,
        "rows": count,
        "requests": count + 1,
        "connections": 4,
        "robots_ns": 500000,
        "index_ns": 1000000,
        "child_ns": 105000000,
        "quota_hits": i % 2,
        "elapsed_ns": (600 + 50 * monitored + 100 * (case == "rolling") + i) * 1000000,
        "cpu_us": 12345,
        "rss_kib": 3333,
        "voluntary": 75,
        "involuntary": i,
        "samples": [[600, 1000, 0, 1500, 1], [7200, 900, 0, 1200, 1]] if monitored else [],
        "spans_ns": spans,
    }


def synthetic(profile):
    origin = "http://127.0.0.1:8123"
    expected = s.reference.expected(origin, s.PROFILES[profile][0])[0]
    rows = [
        trial(profile, expected, i, block, case)
        for i in range(s.ROUNDS)
        for block, case in s.order(i)
    ]
    return {
        "origin": origin,
        "fixture": s.fixture_id(s.documents(*s.PROFILES[profile])),
        "rows": rows,
        "summary": s.summary(rows),
    }


class Recheck(unittest.TestCase):
    def test_counterbalance(self):
        orders = [tuple(s.order(i)) for i in range(8)]
        self.assertEqual(len(set(orders)), 8)
        for position in range(4):
            counts = Counter(order[position] for order in orders)
            self.assertEqual(sorted(counts.values()), [2, 2, 2, 2])
        for order in orders:
            self.assertEqual(order[0][0], order[1][0])
            self.assertEqual(order[2][0], order[3][0])
            self.assertNotEqual(order[0][1], order[1][1])

    def test_full_design(self):
        with patch.dict(s.PROFILES, small=(17, 0), medium=(17, 96)):
            report = {
                "version": "spider 0.33.0",
                "sha256": "a" * 64,
                "python": "3.12",
                "linux": "6",
                "machine": "x86_64",
                "config": s.config(),
                "groups": {profile: synthetic(profile) for profile in s.PROFILES},
            }
            self.assertEqual(s.verify(report), 128)
            del report["groups"]["medium"]
            with self.assertRaisesRegex(ValueError, "profile coverage"):
                s.verify(report)

    def test_medians_and_pairs(self):
        group = synthetic("sparse")
        summary = group["summary"]
        self.assertEqual(summary["plain_fixed"]["elapsed_ms"], 603.5)
        self.assertEqual(summary["plain_fixed"]["service_ms"], 576)
        self.assertEqual(summary["plain_fixed"]["idle_fraction"], 0.75)
        self.assertEqual(summary["plain_fixed"]["crossed"], 0)
        self.assertEqual(summary["monitored_rolling"]["quota_hits"], 4)
        self.assertEqual(summary["monitored_fixed"]["max_gap_ms"], 6.6)
        self.assertEqual(summary["plain_rolling_faster"], 0)
        self.assertEqual(summary["plain_rolling_over_fixed"], 1.1657)
        self.assertEqual(summary["fixed_monitored_over_plain"], 1.0829)
        summary["plain_fixed"]["child_ms"] += 1
        with self.assertRaisesRegex(ValueError, "summary drift"):
            s.verify_group("sparse", group)

    def test_reject_bad_archive(self):
        original = synthetic("sparse")
        for change in [
            {"round": 4},
            {"block": "monitored"},
            {"connections": 3},
            {"rows": 66},
            {"requests": 64},
            {"cpu_us": 0},
            {"voluntary": False},
            {"child_ns": 1},
            {"index_ns": 200000000},
            {"quota_hits": -1},
            {"output_sha256": "b" * 64},
            {"samples": [[100, 1, 0, 1, 1]]},
            {"spans_ns": []},
        ]:
            with self.subTest(change=change):
                group = copy.deepcopy(original)
                group["rows"][0].update(change)
                with self.assertRaises(ValueError):
                    s.verify_group("sparse", group)
        group = copy.deepcopy(original)
        group["rows"][2]["samples"][1][0] = 1
        with self.assertRaises(ValueError):
            s.verify_group("sparse", group)
        original["rows"].pop()
        with self.assertRaises(ValueError):
            s.verify_group("sparse", original)

    def test_wrong_delay_and_boundary(self):
        group = synthetic("uniform")
        spans = group["rows"][0]["spans_ns"]
        spans[0][1] -= 1
        with self.assertRaisesRegex(ValueError, "service span"):
            s.verify_group("uniform", group)
        spans[0][1] += 1
        spans[16], spans[15] = spans[15], spans[16]
        with self.assertRaisesRegex(ValueError, "boundary"):
            s.verify_group("uniform", group)

    def test_bounded_output(self):
        with self.assertRaisesRegex(ValueError, "missing index"):
            clock_child.capture(io.BytesIO(b"partial\n"), 0)
        with patch.object(clock_child, "LIMIT", 8), self.assertRaisesRegex(ValueError, "excessive"):
            clock_child.capture(io.BytesIO(b"123456789\n"), 0)

    @unittest.skipUnless(sys.platform == "linux", "Linux wait4 and alarm required")
    def test_pipe_and_timeout(self):
        old = signal.signal(signal.SIGALRM, clock_child.expired)
        self.addCleanup(signal.signal, signal.SIGALRM, old)
        stats = clock_child.measure(
            [sys.executable, "-I", "-c", "print('a'*200000); print('child')"], False
        )
        self.assertEqual(stats["rows"], 2)
        self.assertLessEqual(stats["index_ns"], stats["child_ns"])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pid"
            cmd = [
                sys.executable,
                "-I",
                "-c",
                "import os,sys,time; open(sys.argv[1],'w').write(str(os.getpid()));time.sleep(10)",
                str(path),
            ]
            with self.assertRaisesRegex(TimeoutError, "deadline"):
                clock_child.measure(cmd, False, deadline=1)
            with self.assertRaises(ChildProcessError):
                os.waitpid(int(path.read_text()), os.WNOHANG)


if __name__ == "__main__":
    unittest.main()
