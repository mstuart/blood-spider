"""Protect the paired comparison from changes to scheduling and units."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repeat


class Timing(unittest.TestCase):
    def setUp(self):
        self.ids = ["one", "two"]
        self.samples = []
        for i, (order, names) in enumerate(repeat.schedule(self.ids)):
            self.assertCountEqual(order, self.ids)
            self.assertEqual(names[0], "candidate" if i % 2 else "previous")
            self.samples.append([[key, 100 if key == "candidate" else 200, 4, 1024] for key in names])

    def test_equal_ticks_and_lower_wall_time(self):
        report = repeat.metrics(self.ids, self.samples, 100)
        self.assertEqual(report["wall"]["candidate_over_previous"], 0.5)
        self.assertEqual(report["wall"]["lower"], 12)
        self.assertEqual(report["worker"]["equal"], 12)
        self.assertEqual(report["readers"]["candidate"]["worker_ms"], 40)

    def test_missing_or_misordered_measurements_fail(self):
        with self.assertRaises(ValueError):
            repeat.metrics(self.ids, self.samples[:-1], 100)
        self.samples[0].reverse()
        with self.assertRaises(ValueError):
            repeat.metrics(self.ids, self.samples, 100)

    def test_zero_counters_fail(self):
        self.samples[-1][1][2] = 0
        with self.assertRaises(ValueError):
            repeat.metrics(self.ids, self.samples, 100)


if __name__ == "__main__":
    unittest.main()
