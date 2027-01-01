"""Synthetic tests for the existing fixed-size Go driver's article adapter."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import go_comparison as go


class GoComparison(unittest.TestCase):
    def test_excludes_padding_and_preserves_errors(self):
        outputs = ["First", " ", "", "", ""]
        issues = {"empty": [1, 2, 3, 4], "errors": {"2": "parser failure"}}
        with patch.object(go, "SLOTS", 5):
            self.assertEqual(list(go.checked(outputs, issues, 3)), [("First", "ok"), ("", "empty"), ("", "error")])
            for bad in [outputs[:3], outputs + [""], ["First", "", "", "Wrong", ""]]:
                with self.assertRaises(ValueError):
                    list(go.checked(bad, issues, 3))
            issues["errors"]["0"] = "mismatch"
            with self.assertRaises(ValueError):
                list(go.checked(outputs, issues, 3))

    def test_report_recomputes_page_means_with_failures(self):
        cohort = {k: [site, "input", "gold"] for k, site in zip("abc", "xxy", strict=True)}
        fixture = (cohort, {k: {"words": 5} for k in cohort}, {}, "pin")
        keys = go.p.page_order(cohort, 0)
        rows = dict(zip(keys, [[5, 5, 2, "ok"], [0, 0, 0, "error"], [0, 0, 0, "empty"]], strict=True))
        with patch.object(go.p, "inputs", return_value=fixture):
            data = go.report(rows)
            self.assertEqual(data["summary"], dict(pages=3, sites=2, word_f1=1/3, four_f1=1/3,
                                                    zero_tokens=2, statuses={"ok": 1, "empty": 1, "error": 1}))
            self.assertEqual(data["rows_sha256"], go.p.fingerprint(rows))
            with self.assertRaises(ValueError):
                go.report(dict(reversed(list(rows.items()))))
            for invalid in [[1, 0, 0, "error"], [5, 6, 0, "ok"], [True, 0, 0, "ok"],
                            [5, 5, 3, "ok"], [5, 0, 0, "other"], [5, 0, 0, "ok", "extra"]]:
                with self.assertRaises(ValueError):
                    go.report({**rows, keys[0]: invalid})

    def test_plain_text_is_not_interpreted_as_markdown(self):
        cohort = {"id": ["site", "input", "gold"]}
        fixture = (cohort, {"id": {"words": 5}}, {}, "pin")
        text = "This is [a test](destination)"
        pages = {"id": ("<article>", "reference")}
        with (patch.object(go.sys, "version_info", (3, 12)), patch.object(go, "version", side_effect=go.PACKAGES.get),
              patch.object(go.p, "inputs", return_value=fixture),
              patch.object(go.p.prospective, "load_pages", return_value=pages),
              patch.object(go, "extract", return_value=[(text, "ok")]), patch.object(go, "engine"),
              patch.object(go, "plain", return_value="This is a test destination") as plain):
            data = go.measure(None, Path(__file__))
            plain.assert_called_once()
            self.assertEqual(data["rows"]["id"], [5, 5, 2, "ok"])


if __name__ == "__main__":
    unittest.main()
