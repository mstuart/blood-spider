"""Standard-library checks for sections.py, without external readers or a build."""

import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sections as bench


class TableSections(unittest.TestCase):
    def test_matrix(self):
        rows = list(bench.fixtures())
        self.assertEqual(len(rows), 96)
        self.assertEqual(len({r["id"] for r in rows}), 96)
        self.assertEqual(len({r["page"] for r in rows}), 24)
        self.assertEqual(rows[0]["page"], "<table><thead><tr><th>Code<th>Cost<tbody><tr><td>Oak"
                                          "<td>10<tr><td>Pine<td>20<tfoot><tr><td>Total<td>30</table>")
        self.assertEqual(rows[0]["expected"], ["10", "20"])
        self.assertEqual(rows[1]["expected"], ["10", "20"])
        self.assertEqual(rows[-4]["expected"], ["7", "10", "20"])
        self.assertEqual(rows[-1]["expected"], ["7"])
        for row in rows:
            shape, bits, _ = row["id"].split("-")
            page = row["page"]
            self.assertEqual(page.count("<tbody>"), 1 if shape == "plain" else 2)
            for tag, bit in zip(("td", "tr", "tbody"), bits, strict=True):
                self.assertEqual(page.count(f"</{tag}>"), int(bit) * page.count(f"<{tag}>"))
        for closed in (True, False):
            page = bench.large_table(closed)
            self.assertEqual(page.count("<tbody>"), 10)
            self.assertEqual(page.count("<tr>"), 1002)
            self.assertEqual(page.count("</tbody>"), 10 if closed else 0)

    def test_errors_are_not_empty_arrays(self):
        output = b'{"ok":true,"values":[]}\n{"ok":false,"error":"limit"}\n'
        reply = subprocess.CompletedProcess([], 1, stdout=output)
        with patch.object(subprocess, "run", return_value=reply):
            values, _ = bench.batch("spider", "default", "css", "td", b'""\n""\n')
            self.assertEqual(values, [[], "limit"])
            reply.returncode = 0
            with self.assertRaises(ValueError):
                bench.batch("spider", "default", "css", "td", b'""\n""\n')
        with self.assertRaises(ValueError):
            bench.decode('{"ok":true,"values":[10]}')

    def test_scores_and_verification(self):
        rows = list(bench.fixtures())
        expected = [row["expected"] for row in rows]
        results = {key: expected.copy() for key in [*bench.RUNS, "cheerio", "lxml"]}
        results["lxml"][1] = ["20", "10"]
        results["previous.default.css"][:2] = [[], "limit"]
        results["candidate.default.css"][2] = []
        large = {kind: {key: {"result": [], "elapsed_ns": [4, 2, 5, 1, 3]} for key in bench.RUNS}
                 for kind in ("omitted", "explicit")}
        builds = {name: {"version": "spider test", "sha256": "0" * 64} for name in bench.BUILDS}
        versions = dict.fromkeys(("node", "cheerio", "parse5", "python", "lxml", "libxml2"), "test")
        report = dict(builds=builds, versions=versions, fixtures=rows, results=results, large=large)
        report["sha256"] = bench.sha256(bench.encoded(report)).hexdigest()
        scores = report["summary"] = bench.summary(rows, results, large)
        self.assertEqual(scores["peer_disagreements"], ["plain-000-direct"])
        self.assertEqual(scores["scores"]["lxml"]["exact"], 95)
        self.assertEqual(scores["changes"]["previous.default->candidate.default.css"],
                         dict(changed=3, gained=2, lost=1, new_nonempty=1, status_changed=1))
        self.assertEqual(scores["large"]["explicit"]["median_ns"]["candidate.repaired.css"], 3)
        bench.verify(json.loads(bench.encoded(report)))
        scores["scores"]["lxml"]["exact"] += 1
        with self.assertRaisesRegex(ValueError, "summary"):
            bench.verify(report)
        scores["scores"]["lxml"]["exact"] -= 1
        large["omitted"]["previous.default.css"]["elapsed_ns"][0] = 7
        with self.assertRaisesRegex(ValueError, "source data"):
            bench.verify(report)


if __name__ == "__main__":
    unittest.main()
