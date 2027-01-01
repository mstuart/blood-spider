"""Check both scoring policies offline without running either reader."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import score, summarize, validate_reference


class TestScore(unittest.TestCase):
    def test_article_repetitions_case_and_short_sequences(self):
        ref = "One one two three"
        self.assertEqual(score(ref, "ONE ONE ONE spam", "ok"), dict(word=0.5, four=0.0, status="ok"))
        self.assertEqual(score(ref, ref.lower(), "ok"), dict(word=1.0, four=0.0, status="ok"))
        self.assertEqual(score("two words", "two words", "ok")["four"], 1.0)

    def test_mixed_normalization(self):
        self.assertEqual(score("海岸 Straße １２", "海 岸 STRASSE 12", "ok", "mixed"),
                         dict(word=1.0, four=1.0, status="ok"))

    def test_partial_and_empty(self):
        ref = "one two three four five six"
        for kind in ("article", "mixed"):
            self.assertEqual(score(ref, "one two three four", "ok", kind),
                             dict(word=0.8, four=0.5, status="ok"))
            for prediction in ("", "  ", "..."):
                self.assertEqual(score(ref, prediction, "ok", kind), dict(word=0.0, four=0.0, status="empty"))
            for status in ("empty", "error"):
                self.assertEqual(score(ref, ref, status, kind), dict(word=0.0, four=0.0, status=status))

    def test_invalid_inputs(self):
        for ref, kind in [(None, "mixed"), ("...", "article"), ("one two three", "mixed"), ("ref", "bad")]:
            with self.assertRaises(ValueError):
                validate_reference(ref, kind)
            with self.assertRaises(ValueError):
                score(ref, "", "error", kind)
        for prediction, status in [(None, "ok"), ("", "unknown")]:
            with self.assertRaises(ValueError):
                score("ref", prediction, status)

    def test_means_by_page_and_site_with_paired_counts_by_page(self):
        rows = []
        ref = "one two three four"
        for kind in ("article", "mixed"):
            full = score(ref, ref, "ok", kind)
            shuffled = score(ref, "four three two one", "ok", kind)
            error = score(ref, "", "error", kind)
            empty = score(ref + " five six", "", "empty", kind)
            longer = score(ref + " five six", ref + " five six", "ok", kind)
            rows.extend([
                dict(kind=kind, id="1", site="a", spider=full, trafilatura=shuffled),
                dict(kind=kind, id="2", site="a", spider=full, trafilatura=error),
                dict(kind=kind, id="3", site="b", spider=empty, trafilatura=longer),
            ])
        report = summarize(rows)
        self.assertEqual(set(summarize(rows[:3])), {"article"})
        self.assertEqual(summarize([]), {})
        for kind, spider, word, four in (("article", 2/3, 2/3, 1/3), ("mixed", 0.5, 0.75, 0.5)):
            self.assertEqual(report[kind], dict(
                pages=3, sites=2,
                spider=dict(word=spider, four=spider, errors=0, empty=1),
                trafilatura=dict(word=word, four=four, errors=1, empty=0),
                paired=dict(word=dict(wins=1, losses=1, ties=1), four=dict(wins=2, losses=1, ties=0)),
            ))
        self.assertNotIn(ref, json.dumps(report))


if __name__ == "__main__":
    unittest.main()
