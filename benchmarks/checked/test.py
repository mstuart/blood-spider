"""Exercise the benchmark checks without subprocesses or third-party packages."""

import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import ARCHIVE, METHODS, MODES, answers, normalize, unique, verify


class Checked(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(ARCHIVE.read_text(encoding="utf-8"), object_pairs_hook=unique)

    def test_source_records(self):
        semantic, selectors = answers()
        self.assertEqual(len(semantic), 294)
        self.assertEqual(semantic.count(None), 72)
        self.assertEqual(sum(a != b for a, b in zip(semantic, selectors, strict=True)), 216)
        verify(self.report)

    def test_reject_wrong_publications(self):
        for mode in ("strict", "schema", "recover", "lxml"):
            with self.subTest(mode=mode):
                prices = self.report["outputs"][mode]["prices"]
                previous = prices[0]
                prices[0] = -1
                with self.assertRaises(ValueError):
                    verify(self.report)
                prices[0] = previous
        self.report["outputs"]["recover"]["statuses"][0] = "conflict"
        with self.assertRaisesRegex(ValueError, "status/value"):
            verify(self.report)

    def test_trials(self):
        sample = self.report["rounds"][0][0]
        sample[1] = False
        with self.assertRaisesRegex(ValueError, "duration"):
            verify(self.report)
        sample[1] = 1
        sample[2] = "0" * 64
        with self.assertRaisesRegex(ValueError, "changed output"):
            verify(self.report)
        self.report["rounds"].pop()
        with self.assertRaisesRegex(ValueError, "round count"):
            verify(self.report)

    def test_order(self):
        orders = [[row[0] for row in entries] for entries in self.report["rounds"]]
        for rank in zip(*orders, strict=True):
            self.assertCountEqual(rank, METHODS)
        for mode in MODES:
            first = sum(order.index("batch." + mode) < order.index("page." + mode) for order in orders)
            self.assertEqual(first, 3)

    def test_summary(self):
        self.report["summary"]["median_ns"]["batch.strict"] += 1
        with self.assertRaisesRegex(ValueError, "summary"):
            verify(self.report)

    def test_invalid_pages(self):
        with self.assertRaisesRegex(ValueError, "invalid envelope"):
            normalize("batch.schema", [{"ok": False, "error": "no_rows"}])
        with self.assertRaisesRegex(ValueError, "invalid keys"):
            normalize("batch.schema", [{"ok": True, "rows": [{"key": "harbor"}] * 3}])


if __name__ == "__main__":
    unittest.main()
