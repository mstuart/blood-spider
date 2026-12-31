"""Check the deletion diagnostic on invented paragraphs and news links."""

from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from preview_losses import dropped_runs, linked_items, profile


class PreviewLosses(unittest.TestCase):
    def test_lost_reference_occurrences_and_whole_paragraph(self):
        label = "<p>Bus routes change.</p><p>Bus stops move again.</p>"
        old = ("Bus routes change.\nBus stops move again.\nSign up!\n", "Bus routes")
        new = ("Bus routes change.\n", "Bus routes")
        freq = Counter(bus=20, stops=2, move=3, again=1)
        row, lines = profile(label, old, new, freq)
        self.assertEqual(len(lines), 2)
        self.assertEqual(row["lost_words"], 4)
        self.assertEqual(row["lost_words_absent"], 3)
        self.assertEqual(row["lost_rare"], 2)
        self.assertEqual(row["lost_extras"], 2)
        self.assertEqual(row["longest_removed_match"], 4)
        self.assertEqual(row["lost_4grams"], 4)
        self.assertEqual(row["paragraphs_lost"], 1)
        self.assertEqual(row["sentence_fragments_lost"], 1)
        self.assertEqual(row["same_nonempty_title"], 1)
        self.assertEqual(row["title_in_reference"], 1)

    def test_no_join_across_retained_text(self):
        row, _ = profile("<p>Red bus.</p>", ("Red\nText\nbus", ""), ("Text", ""), Counter())
        self.assertEqual(row["longest_removed_match"], 1)
        self.assertEqual(row["lost_2grams"], 0)
        self.assertEqual(row["same_nonempty_title"], 0)
        with self.assertRaises(ValueError):
            dropped_runs("First\nLast", "Last\nFirst")

    def test_linked_items_need_both_markers_and_link(self):
        page = """<ul class="news-list"><li class="news-item"><a href="/bus">Bus</a> timetable</li>
        <li class="news-item">Another timetable</li><li><a href="/a">Other</a></li></ul>"""
        self.assertEqual(linked_items(page), [["bus", "timetable"]])


if __name__ == "__main__":
    unittest.main()
