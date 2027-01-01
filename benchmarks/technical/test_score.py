"""Synthetic checks for technical scoring, without reader or corpus dependencies."""

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from technical.score import READERS, digest, score_page, summarize, verify

WORDS = [f"token{i}" for i in range(36)]
TEXT = " ".join(WORDS)
FULL = ("ok", TEXT)
EMPTY = ("empty", "")


def page(key, site, *results):
    outputs = dict(zip(READERS, results, strict=True))
    return {"id": digest(key), "site": site, "scores": score_page(TEXT, outputs)}


class Scores(unittest.TestCase):
    def setUp(self):
        self.rows = [
            page("one", "a", FULL, ("ok", " ".join(reversed(WORDS))), ("ok", " ".join(WORDS[:18]))),
            page("two", "a", ("error", ""), ("rejected", ""), ("ok", "!!!")),
            page("three", "b", ("timeout", ""), FULL, EMPTY),
        ]

    def test_multiplicity_normalization_and_privacy(self):
        source = "ＦＯＯ Straße 汉字 " * 9
        output = "foo STRASSE 汉 字 " * 10
        scores = score_page(source, dict.fromkeys(READERS, ("ok", output)))
        self.assertEqual(scores["words"], 36)
        self.assertEqual(scores["reference_sha256"], digest(source))
        self.assertEqual(scores["spider"], [40, 36, 33, "ok", digest(output)])
        self.assertNotIn("STRASSE", json.dumps(scores))
        self.assertNotIn("Straße", json.dumps(scores, ensure_ascii=False))

    def test_weights_sequence_coverage_and_pairs(self):
        summary = summarize(self.rows)
        self.assertEqual(summary, summarize(self.rows[::-1]))
        sites, pages, macro = summary["sites"], summary["pages"], summary["site_mean"]
        self.assertEqual((pages["count"], macro["count"]), (3, 2))
        self.assertEqual(sites["a"]["readers"]["spider"]["f1"], 1 / 2)
        self.assertEqual(sites["b"]["readers"]["spider"]["f1"], 0)
        self.assertEqual(pages["readers"]["spider"], {
            "f1": 1 / 3, "four": 1 / 3, "coverage": 1 / 3,
            "statuses": {"ok": 1, "empty": 0, "error": 1, "timeout": 1, "rejected": 0},
        })
        self.assertEqual(macro["readers"]["spider"], {"f1": 1 / 4, "four": 1 / 4, "coverage": 1 / 4})
        self.assertEqual(sites["a"]["readers"]["readability"]["f1"], 1 / 3)
        self.assertEqual(sites["a"]["readers"]["readability"]["four"], 5 / 16)
        self.assertEqual(pages["readers"]["readability"]["coverage"], 1 / 3)
        self.assertEqual(pages["paired"]["spider_minus_trafilatura"], {
            "f1": {"wins": 0, "losses": 1, "ties": 2, "difference": -1 / 3},
            "four": {"wins": 1, "losses": 1, "ties": 1, "difference": 0.0},
        })
        self.assertEqual(macro["paired"]["spider_minus_readability"]["four"],
                         {"wins": 1, "losses": 0, "ties": 1, "difference": 3 / 32})

    def test_one_site_all_failures(self):
        summary = summarize([page("one", "a", EMPTY, ("rejected", ""), ("error", ""))])
        self.assertEqual(summary["sites"]["a"], summary["pages"])
        for reader in summary["site_mean"]["readers"].values():
            self.assertEqual(reader, {"f1": 0.0, "four": 0.0, "coverage": 0.0})

    def test_invalid_reader_results(self):
        valid = dict.fromkeys(READERS, FULL)
        for bad in [("ok", " "), ("error", TEXT), ("other", ""), ("ok", b"x"), (), None]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                score_page(TEXT, {**valid, "spider": bad})
        for bad in [{}, {**valid, "extra": EMPTY}]:
            with self.assertRaises(ValueError):
                score_page(TEXT, bad)

    def test_invalid_membership_and_reference(self):
        row = self.rows[0]
        for bad in [[], [row, row], [{}], [row | {"id": "A" * 64}], [row | {"site": ""}]]:
            with self.assertRaises(ValueError):
                summarize(bad)
        for change in [{"words": 35}, {"words": 36.0}, {"reference_sha256": digest("")}, {"extra": 1}]:
            with self.assertRaises(ValueError):
                summarize([row | {"scores": row["scores"] | change}])

    def test_impossible_measurements(self):
        for index, value in [(0, True), (1, 36.0), (1, 37), (2, -1), (2, 34), (3, "empty"),
                             (3, "unknown"), (4, "g" * 64), (4, digest("")), (2, 32)]:
            row = deepcopy(self.rows[0])
            row["scores"]["spider"][index] = value
            with self.subTest(index=index, value=value), self.assertRaises(ValueError):
                summarize([row])
        for bad in [[0, 0, 0, "timeout", digest("partial")], [4, 3, 1, "ok", digest("other")],
                    [4, 5, 0, "ok", digest("other")], [0, 0], None]:
            row = deepcopy(self.rows[1])
            row["scores"]["spider"] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                summarize([row])

    def test_recompute_json_summary_strictly(self):
        rows = self.rows[:1]
        summary = json.loads(json.dumps(summarize(rows), sort_keys=True))
        verify(rows, summary)
        for bad in [True, 1.0, 2]:
            summary["pages"]["count"] = bad
            with self.assertRaisesRegex(ValueError, "summary drift"):
                verify(rows, summary)


if __name__ == "__main__":
    unittest.main()
