"""Standard-library checks for the offline direct row comparison."""

from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import direct_rows
import sections


class DirectRows(unittest.TestCase):
    def test_matrix(self):
        rows = list(direct_rows.fixtures())
        by_id = {r["id"]: r for r in rows}
        self.assertEqual(len(rows), 26)
        self.assertEqual(len(by_id), len(rows))
        self.assertEqual(len({r["page"] for r in rows}), 8)
        self.assertEqual(by_id["tfoot-omitted-direct"]["page"],
                         "<table><tr><td>Oak<td><b>10</b><tr><td>Pine<td><b>20</b>"
                         "<tfoot><tr><td>Total<td><b>30</b></table>")
        for tag in ("tfoot", "tbody"):
            for case in ("omitted", "cells", "explicit"):
                key = f"{tag}-{case}-"
                page = by_id[key + "direct"]["page"]
                self.assertIn(f"<{tag}", page)
                self.assertEqual(page.count("</td>"), 0 if case == "omitted" else 6)
                self.assertEqual(page.count("</tr>"), 3 if case == "explicit" else 0)
                self.assertEqual(f"</{tag}>" in page, case == "explicit")
                self.assertEqual(by_id[key + "direct"]["expected"], ["10", "20"])
                self.assertEqual(by_id[key + "section"]["expected"], ["30"])
                self.assertEqual(by_id[key + "all"]["expected"], ["10", "20", "30"])
            self.assertEqual(by_id[f"{tag}-nested-inner"]["expected"], ["1"])
            self.assertEqual(by_id[f"{tag}-nested-all"]["expected"], ["7", "1", "10", "20", "30"])
        self.assertEqual(by_id["tfoot-nested-section"]["expected"], ["1", "30"])
        self.assertEqual(by_id["tbody-nested-section"]["expected"], ["30"])

    def test_verify(self):
        rows = list(direct_rows.fixtures())
        results = {key: [r["expected"] for r in rows] for key in [*sections.RUNS, "lxml", "cheerio"]}
        direct = [r["id"] for r in rows if r["id"].endswith("-direct")]
        for i, row in enumerate(rows):
            if row["id"] in direct:
                results["cheerio"][i] = []
        results["previous.repaired.css"][:2] = [["10", "20 Total 30"], []]
        builds = {key: {"version": "spider test", "sha256": "1" * 64} for key in sections.BUILDS}
        versions = dict.fromkeys(("node", "cheerio", "parse5", "python", "lxml", "libxml2"), "test")
        report = dict(builds=builds, versions=versions, fixtures=rows, results=results)
        report["sha256"] = sha256(sections.encoded(report)).hexdigest()
        scores = report["summary"] = direct_rows.summary(rows, results)
        self.assertEqual(scores["peer_disagreements"], direct)
        self.assertEqual(scores["selector_disagreements"]["previous.repaired"],
                         ["tfoot-omitted-direct", "tfoot-omitted-section"])
        self.assertEqual(scores["changes"]["previous.repaired->candidate.repaired.css"],
                         dict(changed=2, gained=2, lost=0, new_nonempty=1, status_changed=0))
        direct_rows.verify(json.loads(sections.encoded(report)))
        scores["total"] += 1
        with self.assertRaisesRegex(ValueError, "summary"):
            direct_rows.verify(report)
        scores["total"] -= 1
        results["lxml"][0] = []
        with self.assertRaisesRegex(ValueError, "source data"):
            direct_rows.verify(report)
        rows[0]["page"] = "<table></table>"
        with self.assertRaisesRegex(ValueError, "fixtures"):
            direct_rows.verify(report)


if __name__ == "__main__":
    unittest.main()
