"""Offline validation for XPath, generated article and reader-fallback evidence."""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from postback_layouts import run as layouts
from prose_regions import fallback
from xpath_spacing import compare, timing, tune


def load(path):
    return json.loads((HERE / path).read_bytes())


class ReaderChecks(unittest.TestCase):
    def test_fallback_never_substitutes_for_error_or_timeout(self):
        rows = {s: fallback.ex.counts([], "", s) for s in ["empty", "error", "timeout"]}
        cohort = {s: [s, "", "", "", "", 4] for s in rows}
        for key in rows:
            with self.assertRaisesRegex(ValueError, "retry only empty"):
                result = {} if key == "empty" else {"empty": rows["empty"], key: rows[key]}
                fallback.summarize(rows, result, cohort)
        summary = fallback.summarize(rows, {"empty": rows["empty"]}, cohort)
        self.assertEqual(summary["attempts"], 1)
        self.assertEqual(summary["no_tokens_after_retry"], 1)

    def test_fallback_keeps_site_weighting(self):
        expected = "a b c d".split()
        good = fallback.ex.counts(expected, "a b c d", "ok")
        empty = fallback.ex.counts(expected, "", "empty")
        cohort = {k: [k[0], "", "", "", "", 4] for k in ["a1", "a2", "b1"]}
        strict = dict.fromkeys(cohort, empty)
        retry = {"a1": good, "a2": good, "b1": empty}
        score = fallback.summarize(strict, retry, cohort)
        self.assertEqual(score["word"]["site_f1_after"], .5)
        self.assertEqual(score["word"]["higher"], 2)
        self.assertAlmostEqual(score["four"]["page_f1_after"], 2/3)

    def test_ambiguous_layout_requires_a_clean_empty_exit(self):
        report = load("postback_layouts/results.json")
        reader = report["evidence"]["two-columns"]["spider"]
        reader["stderr"] = "failed"
        with self.assertRaises(ValueError):
            layouts.score(report["evidence"])

    def test_xpath_requires_complete_reference_frames(self):
        report = load("xpath_spacing/results.json")
        report["rows"][0]["lxml"].pop()
        with self.assertRaisesRegex(ValueError, "reference"):
            compare.summarize(report)

    def test_live_version_does_not_change_archived_checks(self):
        report = load("xpath_spacing/results.json")
        report["versions"]["current"] = "spider 0.99.0"
        with self.assertRaisesRegex(ValueError, "unexpected versions"):
            compare.summarize(report)
        next_build = dict(compare.VERSIONS, current="spider 0.99.0")
        self.assertEqual(compare.summarize(report, next_build), report["totals"])

    def test_xpath_rejects_incomplete_candidate(self):
        report = load("xpath_spacing/results.json")
        report["rows"][-1]["current"].pop()
        with self.assertRaisesRegex(ValueError, "frame count"):
            compare.summarize(report)

    def test_recorded_comparisons_use_the_same_two_executables(self):
        tools = load("postback_layouts/results.json")["tools"]
        expected = {"previous": tools["before"]["sha256"], "current": tools["spider"]["sha256"]}
        self.assertEqual(tools["before"]["version"], "spider 0.60.0")
        self.assertEqual(tools["spider"]["version"], "spider 0.61.0")
        self.assertNotEqual(expected["previous"], expected["current"])
        for name, count in (("timing", 1024), ("long", 8192), ("repeat-1024", 1024), ("repeat-8192", 8192)):
            report = load(f"xpath_spacing/{name}.json")
            self.assertEqual(report["pages"], count)
            self.assertEqual(report["binaries"], expected)
        trial = load("xpath_spacing/tune.json")
        self.assertEqual(trial["binaries"]["optimized"], expected["current"])
        self.assertEqual(trial["binaries"]["previous"], expected["previous"])
        article = load("reader_throughput/all61.json")
        before = load("reader_throughput/before61.json")
        self.assertEqual(before["environment"]["binary_sha256"], trial["binaries"]["original"])
        self.assertEqual(before["rows"], article["rows"])
        self.assertEqual(article["environment"]["binary_sha256"], expected["current"])
        for path in ("regions/main61.json", "prose_regions/region61.json"):
            report = load(path)
            self.assertEqual(report["binary_sha256"], expected["current"])
            self.assertEqual(report["version"], tools["spider"]["version"])

    def test_second_pass_matches_the_complete_main_run(self):
        # The main report stores differences against the first measured build.
        # Check output digests as well as scores for every independent retry.
        _, first = fallback.dev.baseline()
        changes = load("regions/main61.json")["changes"]
        retry = load("prose_regions/fallback61.json")["rows"]
        prose = load("prose_regions/region61.json")["rows"]
        empty = {k for k, r in prose.items() if r["prose"][3] == "empty"}
        self.assertTrue(empty)
        self.assertEqual(set(retry), empty)
        for key, row in retry.items():
            self.assertEqual(row, changes.get(key, first[key]["candidate"]), key)

    def test_optimization_requires_distinct_builds_and_recomputed_ratios(self):
        data = load("xpath_spacing/tune.json")
        previous = data["binaries"]["original"]
        data["binaries"]["original"] = data["binaries"]["optimized"]
        with self.assertRaisesRegex(ValueError, "distinct builds"):
            tune.check(data)
        data["binaries"]["original"] = previous
        data["cases"]["lf"]["stats"]["previous"]["wins"] += 1
        with self.assertRaisesRegex(ValueError, "incorrect paired summary"):
            tune.check(data)

    def test_timing_requires_all_orders_and_samples(self):
        report = load("xpath_spacing/timing.json")
        runs = report["cases"]["lf"]["runs"]
        runs[0]["samples"] = 1
        with self.assertRaisesRegex(ValueError, "memory samples"):
            timing.summarize(report)
        runs.pop()
        with self.assertRaisesRegex(ValueError, "order"):
            timing.summarize(report)


if __name__ == "__main__":
    unittest.main()
