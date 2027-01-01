"""Standard-library, deterministic tests for the sustained repaired batch benchmark."""

from copy import deepcopy
from itertools import permutations
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sections
import steady


class Steady(unittest.TestCase):
    def test_schedule_and_controls(self):
        self.assertCountEqual(steady.ORDERS, permutations(steady.BUILDS))
        pages = steady.pages()
        self.assertEqual(pages["omitted"], sections.large_table(False))
        self.assertEqual(pages["explicit"], sections.large_table(True))
        self.assertEqual(pages["title"], "<title>Prices</title>" + pages["explicit"])
        self.assertEqual(steady.EXPECTED, [list(map(str, range(1000)))] * 48)

    def test_sample_checks_every_reply_and_excludes_parent_cpu(self):
        with patch.object(steady, "child_cpu_us", side_effect=[30, 110]), \
                patch.object(sections, "batch", return_value=(steady.EXPECTED, 12345)) as batch:
            sample = steady.sample("cli", "css", b"input")
            batch.assert_called_once_with("cli", "repaired", "css", sections.DIRECT[0], b"input", timed=True)
            self.assertEqual(sample["cpu_us"], 80)
            self.assertEqual(sample["wall_ns"], 12345)
        for last in ([], ["limit"], [[]], [steady.EXPECTED[0][::-1]], steady.EXPECTED[:2]):
            replies = steady.EXPECTED[:-1] + last
            with patch.object(steady, "child_cpu_us", return_value=1), \
                    patch.object(sections, "batch", return_value=(replies, 12345)), \
                    self.assertRaisesRegex(ValueError, "ordered replies"):
                steady.sample("cli", "xpath", b"input")

    @classmethod
    def setUpClass(cls):
        cls.calls = []
        expected = steady.digest(steady.EXPECTED)

        binaries = dict(zip(steady.BUILDS, map(Path, (__file__, steady.__file__, sections.__file__)), strict=True))
        versions = {path: version for version, path in binaries.items()}

        def sample(binary, engine, frames):
            version = versions[binary]
            cls.calls.append((version, engine, len(frames)))
            # Deliberately vary pair denominators so median ratios and ratios of medians differ.
            trial = (len(cls.calls) - 1) // 3 % 7
            times = {"0.56.0": (100, 1, 1, 1, 4, 4, 4), "0.57.0": (100, 2, 2, 2, 2, 2, 2),
                     "0.58.0": (100, 1, 1, 1, 1, 1, 1)}
            ms = times[version][trial] * 48
            return dict(wall_ns=ms * 1_000_000, cpu_us=ms * 500, replies_sha256=expected)

        labels = [f"spider {v}".encode() for v in steady.BUILDS]
        with patch.object(steady, "sample", side_effect=sample), \
                patch.object(steady.subprocess, "check_output", side_effect=labels):
            report = steady.measure(binaries)
        cls.report = json.loads(sections.encoded(report), object_pairs_hook=steady.unique_keys)

    def test_warmups_order_and_paired_summary(self):
        steady.verify(self.report)
        self.assertEqual(self.calls, [
            (v, engine, len(sections.encoded(page) + b"\n") * 48)
            for page in steady.pages().values() for engine in sections.ENGINES
            for order in [steady.BUILDS, *steady.ORDERS] for v in order
        ])
        scores = self.report["summary"]["title.xpath"]
        self.assertEqual(scores["cpu"]["median_ms_per_page"]["0.56.0"], 1.25)
        self.assertEqual(scores["wall"]["median_ms_per_page"]["0.56.0"], 2.5)
        self.assertEqual(scores["cpu"]["paired"]["0.56.0->0.57.0"],
                         dict(median_change_pct=25, faster_pairs=3))
        self.assertEqual(scores["wall"]["paired"]["0.57.0->0.58.0"],
                         dict(median_change_pct=-50, faster_pairs=6))

    def test_reject_corruption(self):
        for field in ("summary", "results", "protocol", "builds"):
            report = deepcopy(self.report)
            report[field] = {}
            with self.assertRaises(ValueError):
                steady.verify(report)

    def test_reject_bad_samples_even_with_new_digest(self):
        for key, bad in (("wall_ns", True), ("cpu_us", 0), ("replies_sha256", "0" * 64), ("extra", 1)):
            report = deepcopy(self.report)
            report["results"]["explicit.css"][-1]["0.56.0"][key] = bad
            report["sha256"] = steady.digest({k: report[k] for k in ("protocol", "builds", "results")})
            with self.assertRaisesRegex(ValueError, "timing|replies"):
                steady.verify(report)
        for n in (0, 5, 7):
            with self.assertRaisesRegex(ValueError, "round count"):
                steady.summary(dict(self.report["results"], **{"omitted.xpath": [{}] * n}))


if __name__ == "__main__":
    unittest.main()
