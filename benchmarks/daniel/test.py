"""Synthetic checks for the metadata selection. No source pages or readers."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_sites as audit


class Selection(unittest.TestCase):
    def test_labels(self):
        self.assertEqual(audit.reference("<p> A &amp; B </p>\n<p>中国</p>"), ["a", "b", "中", "国"])
        self.assertEqual(audit.reference("<p></p>"), [])
        for raw in [
            "",
            "<html><p>bad</p></html>",
            "bad <p>other</p>",
            "<p>x",
            "<p><b>text</b></p>",
            "<p>x</p>junk",
        ]:
            self.assertIsNone(audit.reference(raw))

    def test_source_support(self):
        words = [str(i) for i in range(40)]
        self.assertTrue(audit.supported(words, words[:32]))
        self.assertFalse(audit.supported(words, words[:31]))
        self.assertFalse(audit.supported(words, words[::-1]))
        self.assertFalse(audit.supported(["a"] * 40, ["a"] * 30))

    def test_copies(self):
        obj = audit.Overlap()
        for key, identifier, raw in [
            ("a", "abc", "one"),
            ("b", "abc", "two"),
            ("c", "def", "two"),
            ("d", "xyz", "other"),
        ]:
            obj.add(key, "site", identifier, raw, [key])
        obj.copies()
        self.assertEqual(set(obj.excluded), {"a", "b", "c"})
        self.assertEqual(obj.excluded["b"], {"internal identifier", "internal html"})

    def test_phrases(self):
        words = [str(i) for i in range(72)]
        obj = audit.Overlap()
        obj.add("a", "one", "abc", "first", words)
        obj.add("b", "two", "def", "second", ["z"])
        obj.overlap(words, "a")
        obj.overlap(words[:24] * 5, "b")
        self.assertFalse(obj.excluded)
        obj.overlap(["header"] + words[:36], "b")
        self.assertEqual(set(obj.excluded), {"a", "b"})
        self.assertFalse(obj.contaminated)

    def test_domain_propagation(self):
        obj = audit.Overlap()
        for key, site in [("a", "shared"), ("b", "shared"), ("c", "previous"), ("d", "different")]:
            obj.add(key, site, key, key, [key])
        obj.previous({"previous"}, "a", None, [])
        obj.propagate()
        self.assertEqual(obj.excluded["b"], {"prior overlap on same site"})
        self.assertEqual(obj.excluded["a"], {"prior html"})
        self.assertEqual(obj.excluded["c"], {"prior site"})
        self.assertNotIn("d", obj.excluded)


if __name__ == "__main__":
    unittest.main()
