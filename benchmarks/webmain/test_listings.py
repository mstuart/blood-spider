"""Synthetic checks for the mixed-page collection comparison."""

import sys
import unittest
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import listings


class Comparison(unittest.TestCase):
    def test_status_and_tokens(self):
        for status, code, body in (
            ("empty", 0, b" \n"),
            ("empty", 1, b""),
            ("error", 1, b"broken"),
            ("error", 2, b""),
            ("error", 0, b"\xff"),
            ("ok", 0, b"One two three four"),
        ):
            reply = CompletedProcess([], code, body)
            with self.subTest(status=status, code=code), patch.object(
                listings.subprocess, "run", return_value=reply
            ):
                row = listings.observe("spider", "x", [], ["one", "two", "three", "four"])
                listings.check(row, 4)
                self.assertEqual(row[3], status)
                self.assertEqual(row[2], int(status == "ok"))
        with patch.object(listings.subprocess, "run", side_effect=TimeoutExpired([], 30)):
            self.assertEqual(listings.observe("spider", "x", [], [])[3], "timeout")

    def test_all_outputs_count(self):
        groups = {"initial": ["a", "b"], "later": ["c"]}
        prior = {key: {"words": 4} for key in "abc"}
        blank = listings.counts([], "", "empty")
        good = [4, 4, 1, "ok", listings.digest("a b c d")]
        rows = {key: {"plain": blank, "filtered": good} for key in prior}
        rows["a"]["plain"] = good
        scores = listings.summary(rows, groups, prior)
        self.assertEqual(scores["initial_plain"]["word"], 0.5)
        self.assertEqual(scores["initial_filtered"]["four"], 1)
        self.assertEqual(scores["later_plain"]["empty"], 1)
        for invalid in (
            {**rows, "c": {"plain": good}},
            {"b": rows["b"]},
            {**rows, "c": {"plain": [4, 3, *good[2:]], "filtered": good}},
            {**rows, "c": {"plain": [4, 4, 1, "error", good[4]], "filtered": good}},
        ):
            with self.assertRaises(ValueError):
                listings.summary(invalid, groups, prior)


if __name__ == "__main__":
    unittest.main()
