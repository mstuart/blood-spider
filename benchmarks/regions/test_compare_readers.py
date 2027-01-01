"""Check the difference between per-page and per-site comparisons."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_readers as comparison


class Comparisons(unittest.TestCase):
    def test_each_site_has_one_vote(self):
        result = comparison.paired([("a", 1, 0), ("a", 1, 0), ("b", 0, 1)])
        self.assertAlmostEqual(result["page"]["difference"], 1 / 3)
        self.assertEqual(result["site"]["difference"], 0)
        self.assertEqual((result["wins"], result["losses"], result["ties"]), (2, 1, 0))
        self.assertAlmostEqual(result["site"]["approximate_95"][0], -1.96)
        self.assertAlmostEqual(result["site"]["approximate_95"][1], 1.96)

    def test_copies_of_sites_do_not_reduce_uncertainty(self):
        pairs = [("a", 0, 1), ("b", 1, 0), ("c", 0.5, 0.5)]
        for unit in ["page", "site"]:
            one = comparison.paired(pairs)[unit]
            copies = comparison.paired(pairs * 4)[unit]
            self.assertEqual(one, copies)

    def test_one_site_has_no_site_variance_estimate(self):
        with self.assertRaises(ValueError):
            comparison.paired([("a", 0, 1)])


if __name__ == "__main__":
    unittest.main()
