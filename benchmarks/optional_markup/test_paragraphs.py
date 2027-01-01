"""Standard-library checks for the offline paragraph comparison."""

from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paragraphs
import sections


class Paragraphs(unittest.TestCase):
    def test_matrix(self):
        rows = list(paragraphs.fixtures())
        self.assertEqual(len(set(paragraphs.BOUNDARIES)), 32)
        self.assertEqual(len({row["page"] for row in rows}), 39)
        self.assertEqual(len({(row["css"], row["xpath"]) for row in rows}), 4)
        by_id = {row["id"]: row for row in rows}
        self.assertEqual(len(rows), len(by_id))
        self.assertEqual(len(rows), 156)
        self.assertTrue(by_id["table-price"]["page"].startswith("<!doctype html>"))
        self.assertIn("29</p><div", by_id["explicit-price"]["page"])
        for tag in paragraphs.BOUNDARIES:
            self.assertIn(f"29<{tag} ", by_id[f"{tag}-price"]["page"])
            self.assertEqual(by_id[f"{tag}-price"]["expected"], ["29"])
            self.assertEqual(by_id[f"{tag}-direct"]["expected"], ["was"])
        for tag in paragraphs.INLINE:
            self.assertEqual(by_id[f"{tag}-direct"]["expected"], [])
            self.assertEqual(by_id[f"{tag}-order"]["expected"], ["price", "ship"])
        self.assertEqual(by_id["span-price"]["expected"], ["29 49 each"])
        self.assertEqual(by_id["hr-text"]["expected"], ["29 each 5"])
        self.assertEqual(by_id["div-order"]["expected"], ["price", "was", "ship"])
        for probe in ("price", "direct", "order", "text"):
            self.assertEqual(by_id[f"div-{probe}"]["expected"], by_id[f"explicit-{probe}"]["expected"])

    def test_verify(self):
        rows = list(paragraphs.fixtures())
        results = {run: [row["expected"] for row in rows] for run in [*sections.RUNS, "cheerio", "lxml"]}
        results["previous.repaired.css"][:2] = [["29 49 each 5"], []]
        results["lxml"][1] = []
        builds = {key: {"version": "spider test", "sha256": "1" * 64} for key in sections.BUILDS}
        versions = dict.fromkeys(("node", "cheerio", "parse5", "python", "lxml", "libxml2"), "test")
        report = dict(builds=builds, versions=versions, fixtures=rows, results=results)
        report["sha256"] = sha256(sections.encoded(report)).hexdigest()
        scores = report["summary"] = paragraphs.summary(rows, results)
        self.assertEqual(scores["changes"]["previous.repaired->candidate.repaired.css"],
                         dict(changed=2, gained=2, lost=0, new_nonempty=1, status_changed=0))
        self.assertEqual(scores["peer_disagreements"], ["address-direct"])
        self.assertEqual(scores["selector_disagreements"]["previous.repaired"],
                         ["address-price", "address-direct"])
        paragraphs.verify(json.loads(sections.encoded(report)))
        scores["total"] += 1
        with self.assertRaisesRegex(ValueError, "summary"):
            paragraphs.verify(report)
        scores["total"] -= 1
        results["lxml"][1] = ["was"]
        with self.assertRaisesRegex(ValueError, "source data"):
            paragraphs.verify(report)
        rows[0]["page"] = "<p>changed"
        with self.assertRaisesRegex(ValueError, "fixtures"):
            paragraphs.verify(report)


if __name__ == "__main__":
    unittest.main()
