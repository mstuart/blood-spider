"""Check paired prose comparisons on invented observations."""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_prose import comparison, site_counts
from test_prose import digest, fixture, prose


class Paired(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows, cls.cohort, cls.old = fixture()
        cls.before = prose.report("spider 0.39.0", digest("old"), rows, cls.cohort, cls.old)
        new = copy.deepcopy(rows)
        new["a"]["text"] = new["b"]["text"] = rows["c"]["text"]
        new["c"]["text"] = rows["a"]["text"]
        new["a"]["markdown"] = [12, 4, 1, "ok", digest("noisy")]
        new["b"]["markdown"] = [4, 4, 1, "ok", digest("different bytes")]
        cls.after = prose.report("spider 0.40.0", digest("new"), new, cls.cohort, cls.old)
        cls.result = comparison(cls.before, cls.after, cls.cohort, cls.old, pages=True)

    def test_two_gains_and_one_loss_balance_by_site(self):
        text = self.result["text"]
        self.assertEqual(text["word"]["site_difference"], 0)
        self.assertEqual(text["word"]["page_difference"], 1 / 3)
        self.assertEqual(text["word"]["paired95"], [-1, 1])
        self.assertEqual(text["word"]["statuses"], {"empty -> ok": 1, "error -> ok": 1, "ok -> empty": 1})
        self.assertEqual(text["word_sites"], {"better": 1, "worse": 1, "tied": 0})
        self.assertEqual((text["matches_gained"], text["matches_lost"], text["matched_delta"]), (8, 4, 4))
        self.assertEqual((text["pages_gaining_matches"], text["pages_losing_matches"]), (2, 1))

    def test_markdown_counts_digest_only_changes_and_unchanged_sites(self):
        md = self.result["markdown"]
        self.assertEqual((md["changed_pages"], md["changed_sites"]), (2, 1))
        self.assertEqual(md["extra_delta"], 8)
        self.assertEqual((md["extras_gained"], md["extras_lost"]), (8, 0))
        self.assertEqual((md["pages_gaining_extras"], md["pages_losing_extras"]), (1, 0))
        self.assertEqual(md["changes"]["b"]["matched_delta"], 0)
        self.assertEqual(md["word"]["paired95"], [-0.25, 0])
        self.assertEqual(md["word"]["tied"], 2)
        self.assertEqual(md["word_sites"], {"better": 0, "worse": 1, "tied": 1})

    def test_exact_site_ties(self):
        # A gain of 0.1 and 0.2 cancels a loss of 0.3 on the same site.
        cohort = {key: ["lang", "site", None, None, 4] for key in "abc"}
        pairs = {k: {"candidate": [16, a], "previous": [16, b]}
                 for k, a, b in (("a", 1, 0), ("b", 2, 0), ("c", 0, 3))}
        self.assertEqual(site_counts(pairs, cohort), {"better": 0, "worse": 0, "tied": 1})

    def test_verify_both_inputs(self):
        for index in (0, 1):
            pair = copy.deepcopy([self.before, self.after])
            pair[index]["summary"]["readers"]["text"]["site_f1"] = -1
            with self.assertRaisesRegex(ValueError, "report drift"):
                comparison(*pair, self.cohort, self.old)


if __name__ == "__main__":
    unittest.main()
