"""Synthetic site resampling checks. Run from the repository root."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import article69_intervals as analysis

FULL = [4, 0, 0, 1, 0, 0]
SCRAMBLED = [4, 0, 0, 0, 1, 1]
BLANK = [0, 0, 4, 0, 0, 1]


class Intervals(unittest.TestCase):
    def test_paired_sites_and_page_weighting(self):
        pages = dict(a=["one"], b=["one"], c=["two"])
        rows = dict(previous=dict.fromkeys(pages, BLANK),
                    default=dict(a=FULL, b=BLANK, c=BLANK),
                    resolve_streams=dict(a=FULL, b=SCRAMBLED, c=FULL),
                    trafilatura=dict(a=BLANK, b=SCRAMBLED, c=FULL))
        result = analysis.estimates(pages, rows, 200)
        self.assertEqual((result["pages"], result["sites"]), (3, 2))
        self.assertEqual(result["mean_page_f1"]["trafilatura"], dict(word=2/3, four=1/3))
        self.assertEqual(result["paired"]["default_minus_trafilatura"],
                         dict(difference=dict(word=-1/3, four=0), interval_95=dict(word=[-1, 0], four=[-1, 0.5])))
        self.assertEqual(result["paired"]["resolve_streams_minus_default"]["difference"],
                         dict(word=2/3, four=1/3))
        self.assertEqual(result["paired"]["resolve_streams_minus_previous"]["difference"],
                         dict(word=1, four=2/3))
        one = analysis.estimates({"a": pages["a"], "b": pages["b"]}, rows, 80)
        self.assertEqual(one["paired"]["default_minus_trafilatura"]["interval_95"],
                         dict(word=[0, 0], four=[0.5, 0.5]))


if __name__ == "__main__":
    unittest.main()
