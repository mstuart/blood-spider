"""Synthetic development replay and report checks using only the standard library."""

import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from technical import development as dev


class Development(unittest.TestCase):
    def setUp(self):
        self.text = " ".join(f"reference{i}" for i in range(48))
        self.inputs = [(dev.digest(str(i)), dev.digest("site"), f"<p>private{i}</p>".encode(), self.text)
                       for i in range(2)]
        self.first = {"rows": [
            dict(id=key, site=site, scores=dev.score.score_page(text, {k: ("ok", text) for k in dev.score.READERS}))
            for key, site, _, text in self.inputs
        ]}
        self.rows = copy.deepcopy(self.first["rows"])

    def build(self):
        return dev.report("spider 0.45.0", dev.digest("binary"), self.rows, self.first)

    def test_spider_only_and_zero_for_failure(self):
        with patch.object(dev.drivers, "run", side_effect=[("ok", "replacement"), ("timeout", "")]) as run:
            self.rows = dev.observe(Path("reader"), self.inputs, self.first)
        self.assertEqual(run.call_args_list, [call(["reader", "prose", "INPUT", "--large-file"], item[2])
                                              for item in self.inputs])
        saved = self.build()
        dev.verify(json.loads(json.dumps(saved)), self.first)
        summary = saved["summary"]["pages"]["readers"]
        self.assertEqual(summary["spider"]["statuses"]["timeout"], 1)
        self.assertEqual(summary["spider"]["coverage"], 0.5)
        self.assertEqual(summary["spider"]["f1"], 0)
        self.assertEqual(summary["readability"]["f1"], 1)
        self.assertEqual(self.first["rows"][0]["scores"]["spider"][0], 48)
        for private in ("private0", "reference0", "replacement"):
            self.assertNotIn(private, json.dumps(saved))

    def test_missing_reordered_or_changed_inputs(self):
        key, site, html, _ = self.inputs[0]
        with patch.object(dev.drivers, "run", return_value=("empty", "")):
            for inputs in (self.inputs[:1], self.inputs * 2, self.inputs[::-1], [(key, site, html, "new")]):
                with self.assertRaises(ValueError):
                    dev.observe(Path("reader"), inputs, self.first)

    def test_peers_and_page_identity_are_immutable(self):
        for peer in dev.score.READERS[1:]:
            self.rows = copy.deepcopy(self.first["rows"])
            self.rows[0]["scores"][peer] = [0, 0, 0, "empty", dev.digest("")]
            with self.assertRaisesRegex(ValueError, "peer"):
                self.build()
        for rows in (self.first["rows"][::-1], self.first["rows"][:1]):
            self.rows = rows
            with self.assertRaises(ValueError):
                self.build()

    def test_invalid_status_count_or_digest(self):
        for row in ([1, 1, 0, "ok", dev.digest(self.text)], [48, 49, 0, "ok", dev.digest("other")],
                    [1, 1, 0, "timeout", dev.digest("")], [0, 0, 0, "empty", "bogus"],
                    [True, 0, 0, "ok", dev.digest("other")]):
            self.rows[0]["scores"]["spider"] = row
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.build()

    def test_report_integrity(self):
        saved = self.build()
        for key, value in (("development", "spider 0.46.0"), ("binary_sha256", dev.digest("different")),
                           ("script_sha256", dev.digest("different")), ("first_sha256", dev.digest("other")),
                           ("summary", {}), ("sha256", "wrong"), ("extra", "unexpected")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                dev.verify({**saved, key: value}, self.first)


if __name__ == "__main__":
    unittest.main()
