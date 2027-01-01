import unittest

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from stream_intervals import interval


class SiteIntervals(unittest.TestCase):
    def test_repeated_articles_stay_together(self):
        self.assertEqual(interval([(2, 1, -1), (1, 0.5, -0.5)], 80),
                         dict(word=[0.5, 0.5], four=[-0.5, -0.5]))

    def test_both_directions_can_appear(self):
        self.assertEqual(interval([(3, 3, -3), (1, -1, 1)], 200),
                         dict(word=[-1, 1], four=[-1, 1]))


if __name__ == "__main__":
    unittest.main()
