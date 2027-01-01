"""Standard-library checks for the offline optgroup comparison."""

from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import optgroups
import sections


class Optgroups(unittest.TestCase):
    def test_matrix(self):
        rows = list(optgroups.fixtures())
        self.assertEqual(len(rows), 24)
        self.assertEqual(len({row["id"] for row in rows}), 24)
        self.assertEqual(len({row["page"] for row in rows}), 6)
        self.assertEqual(len({(row["css"], row["xpath"]) for row in rows}), 4)
        by_id = {row["id"]: row["expected"] for row in rows}
        self.assertEqual(by_id["omitted-both-direct"], [])
        self.assertEqual(by_id["omitted-groups-grouped"], ["Oak", "Ash"])
        self.assertEqual(by_id["leading-option-direct"], ["All"])
        self.assertEqual(by_id["mixed-labels"], ["A", "B", "C"])
        self.assertEqual(by_id["mixed-all"], ["All", "Oak", "Pine", "Ash", "Elm"])
        for probe in ("labels", "grouped", "direct", "all"):
            for shape in ("omitted-both", "groups-closed"):
                self.assertEqual(by_id[f"{shape}-{probe}"], by_id[f"fully-closed-{probe}"])

    def test_verify(self):
        rows = list(optgroups.fixtures())
        results = {name: [row["expected"] for row in rows] for name in [*sections.RUNS, "cheerio", "lxml"]}
        results["lxml"][0] = ["A"]
        results["previous.repaired.css"][:2] = [[], "limit"]
        builds = {key: {"version": "spider test", "sha256": "1" * 64} for key in sections.BUILDS}
        versions = dict.fromkeys(("node", "cheerio", "parse5", "python", "lxml", "libxml2"), "test")
        report = dict(builds=builds, versions=versions, fixtures=rows, results=results)
        report["sha256"] = sha256(sections.encoded(report)).hexdigest()
        scores = report["summary"] = optgroups.summary(rows, results)
        self.assertEqual(scores["peer_disagreements"], ["omitted-both-labels"])
        self.assertEqual(scores["selector_disagreements"]["previous.repaired"],
                         ["omitted-both-labels", "omitted-both-grouped"])
        self.assertEqual(scores["scores"]["candidate.repaired.css"]["differs_from_lxml"], 1)
        self.assertEqual(scores["changes"]["previous.repaired->candidate.repaired.css"],
                         dict(changed=2, gained=2, lost=0, new_nonempty=1, status_changed=1))
        optgroups.verify(json.loads(sections.encoded(report)))
        scores["total"] += 1
        with self.assertRaisesRegex(ValueError, "summary"):
            optgroups.verify(report)
        scores["total"] -= 1
        results["lxml"][0] = []
        with self.assertRaisesRegex(ValueError, "source data"):
            optgroups.verify(report)
        rows[0]["expected"] = []
        with self.assertRaisesRegex(ValueError, "fixtures"):
            optgroups.verify(report)


if __name__ == "__main__":
    unittest.main()
