"""Check paragraph and occurrence counts without an archive or Spider binary."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout_losses import lost_occurrences, profile


class LayoutLosses(unittest.TestCase):
    def test_lost_phrases_despite_equal_word_counts(self):
        gold = "red bus red bus now".split()
        change = lost_occurrences(gold, gold, "red bus bus red now".split())
        self.assertEqual(change["lost_1grams"], 0)
        self.assertEqual(change["lost_2grams"], 2)
        self.assertEqual(change["pages_losing_2grams"], 1)
        self.assertEqual(change["lost_4grams"], 2)
        self.assertEqual(lost_occurrences(gold, ["red"] * 3, ["red"])["lost_1grams"], 1)

    def test_title_loss_and_later_gain(self):
        paragraphs = [["change"], ["bridge", "opens"], ["route", "change"]]
        result = profile(paragraphs, [["change", "today"]], ["change", "bridge", "opens"],
                         ["bridge", "opens", "route", "change"])
        # A second copy preserves the original one-word title match.
        self.assertEqual(result["first_lost"], 0)
        self.assertEqual(result["later_gained"], 1)
        self.assertEqual(result["later_lost"], 0)
        paragraphs[0] = ["new", "change"]
        result = profile(paragraphs, [["new", "change", "today"]], ["new", "change", "bridge", "opens"],
                         ["bridge", "opens", "route", "change"])
        self.assertEqual(result["first_lost"], 1)
        self.assertEqual(result["first_lost_matching_title"], 1)
        self.assertEqual(result["later_lost_1grams"], 0)

    def test_one_gain_cannot_cancel_a_loss(self):
        old = ["one", "two", "three", "four"]
        new = ["five", "six", "seven", "eight"]
        result = profile([["title"], old, new], [], ["title", *old], new)
        self.assertEqual(result["first_lost_matching_title"], 0)
        self.assertEqual(result["later_matched_before"], 1)
        self.assertEqual(result["later_lost"], 1)
        self.assertEqual(result["later_gained"], 1)
        self.assertEqual(result["later_lost_1grams"], 4)
        self.assertEqual(result["later_lost_4grams"], 1)


if __name__ == "__main__":
    unittest.main()
