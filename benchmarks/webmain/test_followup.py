"""Exercise the development scorer with synthetic status and count changes."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import followup as study
from run import counts


def observation(status="ok", words=8):
    text = "x " * words
    return [words, words, max(0, words - 3), status, study.digest(text)]


class Followup(unittest.TestCase):
    def setUp(self):
        self.groups = {"initial": ["earlier"], "later": ["a", "b", "c"]}
        self.previous = {}
        for key in ("earlier", "a", "b", "c"):
            self.previous[key] = {
                "words": 8,
                "candidate_text": observation(),
                "candidate_md": observation(),
                "trafilatura_text": observation(),
                "trafilatura_md": observation(),
            }
        self.previous["a"]["candidate_md"] = observation("error", 0)

    def test_different_statuses_count(self):
        data = {"md": {"a": observation(), "b": observation("empty", 0)}, "text": {"c": observation("timeout", 0)}}
        score = study.scores(data, self.groups, self.previous)
        self.assertEqual(score["initial_md"]["changed"], 0)
        self.assertEqual(score["initial_text"]["current"], 1)
        md = score["later_md"]
        self.assertEqual((md["changed"], md["better"], md["worse"]), (2, 1, 1))
        self.assertEqual(md["previous"], md["current"])
        self.assertEqual((md["empty"], md["errors"]), (1, 0))
        self.assertEqual(score["later_text"]["errors"], 1)
        self.assertAlmostEqual(score["later_text"]["current"], 2 / 3)
        self.assertEqual(score["later_text"]["trafilatura"], 1)

    def test_reordered_windows_can_share_four_grams(self):
        self.previous["b"]["words"] = 7
        row = counts("a b c d a b c".split(), "d a b c d a b", "ok")
        self.assertEqual(row[:3], [7, 6, 4])
        result = study.scores({"md": {"b": row}, "text": {}}, self.groups, self.previous)
        self.assertEqual(result["later_md"]["changed"], 1)

    def test_corrupt_results_cannot_disappear_in_averages(self):
        for patch in (
            {"unknown": observation()},
            {"b": observation()},
            {"b": observation("empty", 3)},
            {"b": observation("ok", 0)},
            {"b": observation(words=10)},
            {"b": [8, 3, 1, "ok", study.digest("x")]},
            {"b": [8, 4, 5, "ok", study.digest("x")]},
            {"b": [2, 2, 1, "ok", study.digest("x")]},
        ):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                study.scores({"md": patch, "text": {}}, self.groups, self.previous)


if __name__ == "__main__":
    unittest.main()
