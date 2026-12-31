"""Exercise the verifier and command selection without launching a server or a client."""

import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run
from run import suite


class WindowTail(unittest.TestCase):
    def test_archive_without_binaries(self):
        with patch.object(suite.subprocess, "run", side_effect=AssertionError):
            data = json.loads(run.ARCHIVE.read_bytes())
            self.assertEqual(run.verify(data, True), (["http", "https"], 16))

    def test_reject_drift(self):
        for key, invalid in [
            ("rows", 64),
            ("concurrency", 5),
            ("requests", 65),
            ("round", 1),
            ("elapsed_ms", 0),
            ("service_span_ms", 1),
            ("service_total_ms", 0),
            ("crossed", 1),
            ("busy_fraction", 0),
            ("output_sha256", "0" * 64),
            ("delay_ms", [9] * 64),
            ("spans_us", [[0, 10000]] * 64),
        ]:
            with self.subTest(key=key):
                data = json.loads(run.ARCHIVE.read_bytes())
                data["runs"]["https/sparse"]["samples"][0][key] = invalid
                with self.assertRaises(RuntimeError):
                    run.verify(data, True)

    def test_reject_source_and_summary_drift(self):
        data = json.loads(run.ARCHIVE.read_bytes())
        data["sha256"]["runner"] = "a" * 64
        with self.assertRaisesRegex(RuntimeError, "archived driver"):
            run.verify(data, True)
        data = json.loads(run.ARCHIVE.read_bytes())
        data["runs"]["http/sparse"]["summary"]["window"]["elapsed_ms"] += 1
        with self.assertRaisesRegex(RuntimeError, "summary drift"):
            run.verify(data, True)

    def test_rolling_only_changes_one_flag(self):
        widths = suite.profiles("http", 16, True)
        site = SimpleNamespace(
            lock=threading.Lock(),
            url="http://127.0.0.1:1",
            pages=suite.documents(65, 0),
        )
        flags = []
        with patch.object(
            suite.subprocess, "run", side_effect=InterruptedError
        ) as start:
            for case in ("window16", "rolling"):
                with self.assertRaises(InterruptedError):
                    suite.trial(
                        site,
                        {},
                        case,
                        suite.delays(0, "uniform"),
                        {"spider": "test-cli"},
                        widths[case],
                    )
                flags.append(start.call_args.args[0])
        self.assertEqual(flags[1], [*flags[0], "--rolling"])
        self.assertEqual(flags[0][flags[0].index("--window") + 1], "16")
        self.assertNotIn("--https-pool", flags[0])

    def test_wider_comparison_preserves_http_and_four_jobs(self):
        self.assertEqual(suite.profiles("http", 64), suite.profiles("http", 16))
        widths = suite.profiles("https", 64)
        self.assertEqual(list(widths.values()), [16, 64, None])
        site = SimpleNamespace(
            lock=threading.Lock(),
            url="https://127.0.0.1:1",
            pages=suite.documents(65, 0),
        )
        binaries = {"spider": "test-cli", "spider-pool": "test-worker"}
        for case, width in widths.items():
            if case == "peer":
                continue
            with patch.object(
                suite.subprocess, "run", side_effect=InterruptedError
            ) as start:
                with self.assertRaises(InterruptedError):
                    suite.trial(
                        site, {}, case, suite.delays(0, "sparse"), binaries, width
                    )
                command = start.call_args.args[0]
                self.assertEqual(command[command.index("--window") + 1], str(width))
                self.assertEqual(command[command.index("--jobs") + 1], "4")
                self.assertEqual(
                    command[command.index("--https-pool") + 1], binaries["spider-pool"]
                )


if __name__ == "__main__":
    unittest.main()
