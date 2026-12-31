"""Check development comparisons without any news text."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare
from test_development import example


class Comparison(unittest.TestCase):
    def test_counts_text_removed_even_when_f1_rises(self):
        cohort, _, blank, correct = example()
        noisy = [12, 4, 1, "ok", "a" * 64]
        short = [3, 3, 0, "ok", "b" * 64]
        before = dict(a=noisy, b=blank, c=correct)
        after = dict(a=short, b=correct, c=correct)
        summary = compare.compare(before, after, cohort)["summary"]
        self.assertEqual(summary["word"], dict(higher=2, lower=0, tied=1))
        self.assertEqual(summary["four"], dict(higher=1, lower=1, tied=1))
        self.assertEqual(summary["extra_delta"], -8)
        self.assertEqual(summary["matched_delta"], 3)
        self.assertEqual(summary["lost_matches"], 1)
        self.assertEqual(summary["changed_sites"], 1)

    def test_reverted_page_restores_original(self):
        group, old, blank, correct = example()
        base = compare.dev.report("spider 0.32.0", {"a": correct}, group, old)
        new = compare.dev.report("spider 0.35.0", {}, group, old)
        after = compare.expand(new, group, old)
        self.assertEqual(after["a"], blank)
        result = compare.compare(compare.expand(base, group, old), after, group)
        self.assertEqual(result["changes"]["a"]["status"], ["ok", "empty"])
        self.assertEqual(result["summary"]["word"]["lower"], 1)
        base["current"]["word"]["by_site"] = 1.0
        with self.assertRaises(ValueError):
            compare.expand(base, group, old)
        with self.assertRaises(ValueError):
            compare.compare(after, {"a": blank}, group)


if __name__ == "__main__":
    unittest.main()
