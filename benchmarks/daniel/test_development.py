"""Check development deltas with invented observations and no article text."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import development as dev


def example():
    cohort = {
        "a": ["one", "site1", None, None, 4],
        "b": ["one", "site1", None, None, 4],
        "c": ["two", "site2", None, None, 4],
    }
    blank = [0, 0, 0, "empty", dev.digest("")]
    correct = [4, 4, 1, "ok", dev.digest("one two three four")]
    rows = {
        key: {name: blank for name in dev.original.READERS}
        for key in cohort
    }
    return cohort, rows, blank, correct


class Changes(unittest.TestCase):
    def test_site_balance_and_failures(self):
        cohort, old, _, correct = example()
        result = dev.report("spider 0.32.0", {"c": correct}, cohort, old)
        self.assertEqual(result["baseline"]["statuses"]["empty"], 3)
        self.assertEqual(result["current"]["word"]["by_site"], 0.5)
        self.assertEqual(result["current"]["four"]["by_page"], 1 / 3)
        self.assertEqual(result["words_vs_baseline"], {"higher": 1, "lower": 0, "tied": 2})
        self.assertEqual(result["current"]["statuses"]["empty"], 2)

    def test_loss_and_same_score_with_different_bytes(self):
        cohort, old, blank, correct = example()
        old["a"]["candidate"] = correct
        old["c"]["candidate"] = correct
        different = [*correct[:-1], dev.digest("One TWO three four")]
        result = dev.report("spider 0.32.0", {"a": blank, "c": different}, cohort, old)
        self.assertEqual(result["words_vs_baseline"], {"higher": 0, "lower": 1, "tied": 2})
        self.assertEqual(len(result["changes"]), 2)

    def test_bad_patch(self):
        cohort, old, blank, correct = example()
        for changes in (
            {"z": correct},
            {"a": blank},
            {"c": correct, "b": correct},
            {"b": [4, 3, 1, *correct[3:]]},
            {"c": [4, 4, 1, "error", correct[4]]},
            {"a": [True, *correct[1:]]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                dev.report("spider 0.32.0", changes, cohort, old)


if __name__ == "__main__":
    unittest.main()
