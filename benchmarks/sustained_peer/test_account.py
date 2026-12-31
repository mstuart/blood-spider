"""Synthetic tests for service-time accounting."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from account import account


class AccountingTests(unittest.TestCase):
    def test_two_jobs(self):
        row = {"ms": 25, "robots_ns": 3_000_000, "service_ns": [2_000_000, 6_000_000, 10_000_000]}
        self.assertEqual(account(row, 2), {
            "active": 22, "work": 13, "partial": 3, "gaps": 2, "outside": 4,
        })

    def test_invalid(self):
        for bins in ([True, 0, 0], [0, -1, 0], [0, 0], [0, 0, 3_000_001]):
            with self.assertRaises(ValueError):
                account({"ms": 3, "robots_ns": 0, "service_ns": bins}, 2)


if __name__ == "__main__":
    unittest.main()
