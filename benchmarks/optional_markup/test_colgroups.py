"""Standard-library checks for the offline column group comparison."""

from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import colgroups
import sections


class ColumnGroups(unittest.TestCase):
    def test_matrix(self):
        rows = list(colgroups.fixtures())
        by_id = {r["id"]: r for r in rows}
        self.assertEqual(len(rows), 25)
        self.assertEqual(len(by_id), len(rows))
        self.assertEqual(len({r["page"] for r in rows}), 8)
        for case, first, second in (("omitted", "", ""), ("first-closed", "</colgroup>", ""),
                                    ("second-closed", "", "</colgroup>"), ("both-closed", "</colgroup>", "</colgroup>")):
            page = (f"<table><colgroup id=item><col>{first}<colgroup id=price><col>{second}"
                    "<thead><tr><th>Route<th>Fare<tbody><tr><td>Bus<td>21<tr><td>Rail<td>25"
                    "<tfoot><tr><td>Total<td>46</table>")
            for name, expected in (("groups", ["item", "price"]), ("head", ["Fare"]),
                                   ("body", ["21", "25"]), ("foot", ["46"])):
                probe = by_id[f"{case}-{name}"]
                self.assertEqual(probe["page"], page)
                self.assertEqual(probe["expected"], expected)
        for case, tag in (("body", "tbody"), ("footer", "tfoot"), ("direct", "tr")):
            probe = by_id[case + "-groups"]
            self.assertIn(f"<col><{tag}>", probe["page"])
            self.assertEqual(probe["expected"], ["item"])
        self.assertNotIn("<tbody>", by_id["direct-direct"]["page"])
        self.assertEqual(by_id["nested-groups"]["expected"], ["item", "inner"])
        self.assertEqual(by_id["nested-body"]["expected"], ["7", "21", "25"])
        self.assertEqual(by_id["nested-inner"]["expected"], ["7"])

    def test_verify(self):
        rows = list(colgroups.fixtures())
        results = {key: [r["expected"] for r in rows] for key in [*sections.RUNS, "lxml", "cheerio"]}
        ids = [r["id"] for r in rows]
        results["cheerio"][ids.index("direct-direct")] = []
        results["previous.repaired.xpath"][ids.index("omitted-groups")] = ["item"]
        results["previous.repaired.xpath"][ids.index("omitted-body")] = []
        builds = {key: {"version": "spider test", "sha256": "1" * 64} for key in sections.BUILDS}
        versions = dict.fromkeys(("node", "cheerio", "parse5", "python", "lxml", "libxml2"), "test")
        report = dict(builds=builds, versions=versions, fixtures=rows, results=results)
        report["sha256"] = sha256(sections.encoded(report)).hexdigest()
        scores = report["summary"] = colgroups.summary(rows, results)
        self.assertEqual(scores["peer_disagreements"], ["direct-direct"])
        self.assertEqual(scores["selector_disagreements"]["previous.repaired"], ["omitted-groups", "omitted-body"])
        self.assertEqual(scores["changes"]["previous.repaired->candidate.repaired.xpath"],
                         dict(changed=2, gained=2, lost=0, new_nonempty=1, status_changed=0))
        colgroups.verify(json.loads(sections.encoded(report)))
        scores["total"] += 1
        with self.assertRaisesRegex(ValueError, "summary"):
            colgroups.verify(report)
        scores["total"] -= 1
        results["lxml"][0] = []
        with self.assertRaisesRegex(ValueError, "source data"):
            colgroups.verify(report)
        rows[0]["page"] = "<table></table>"
        with self.assertRaisesRegex(ValueError, "fixtures"):
            colgroups.verify(report)


if __name__ == "__main__":
    unittest.main()
