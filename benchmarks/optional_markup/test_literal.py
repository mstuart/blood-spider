"""Standard-library checks for the offline omission and literal text comparison."""

from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import literal
import sections


def sample_report():
    rows = list(literal.fixtures())
    results = {key: [r["expected"] for r in rows] for key in [*sections.RUNS, "lxml", "cheerio"]}
    # Both peers can be wrong. They do not supply the answer key.
    results["lxml"][0] = results["cheerio"][0] = ["a"]
    results["lxml"][1] = ["Oak10", "Pine20"]
    results["previous.repaired.css"][:2] = [[], "parse error"]
    builds = {key: {"version": "spider test", "sha256": "1" * 64} for key in sections.BUILDS}
    versions = dict.fromkeys(("node", "cheerio", "parse5", "python", "lxml", "libxml2"), "test")
    report = dict(builds=builds, versions=versions, fixtures=rows, results=results)
    report["sha256"] = sha256(sections.encoded(report)).hexdigest()
    report["summary"] = literal.summary(rows, results)
    return json.loads(sections.encoded(report), object_pairs_hook=literal.unique_keys)


class Literal(unittest.TestCase):
    def test_matrix(self):
        rows = list(literal.fixtures())
        cases = {r["id"]: r for r in rows}
        self.assertEqual(len(rows), 39)
        self.assertEqual(len(cases), len(rows))
        self.assertEqual(len({r["page"] for r in rows}), 13)
        for kind, ends, values in (("table", ("td", "tr"), ["10", "20"]),
                                   ("list", ("li",), ["Pine"]),
                                   ("definitions", ("dt", "dd"), ["10", "11", "20"])):
            for probe in ("order", "paragraphs", "values"):
                omitted = cases[f"{kind}-omitted-{probe}"]
                closed = cases[f"{kind}-explicit-{probe}"]
                for tag in ("p", *ends):
                    self.assertIn(f"</{tag}>", closed["page"])
                    self.assertNotIn(f"</{tag}>", omitted["page"])
                self.assertEqual(omitted["expected"], closed["expected"])
            self.assertEqual(cases[f"{kind}-omitted-values"]["expected"], values)

        for tag in ("textarea", "title", "iframe", "xmp", "noembed", "noframes"):
            self.assertEqual(cases[tag + "-links"]["expected"], ["/live"])
            self.assertEqual(cases[tag + "-fields"]["expected"], ["stock"])
            amp = "&" if tag in ("textarea", "title") else "&amp;"
            self.assertEqual(cases[tag + "-text"]["expected"],
                             [f'<a href="/fake">Ghost {amp} Co</a><input name="fake">'])
        self.assertEqual(cases["div-links"]["expected"], ["/fake", "/live"])
        self.assertEqual(cases["div-fields"]["expected"], ["fake", "stock"])
        self.assertEqual(cases["div-text"]["expected"], ["Ghost & Co"])

    def test_scores(self):
        report = sample_report()
        literal.verify(report)
        scores = report["summary"]
        self.assertEqual(scores["scores"]["cheerio"]["exact"], 38)
        self.assertEqual(scores["scores"]["lxml"]["exact"], 37)
        self.assertEqual(scores["peer_disagreements"], ["table-omitted-paragraphs"])
        self.assertEqual(scores["selector_disagreements"]["previous.repaired"],
                         ["table-omitted-order", "table-omitted-paragraphs"])
        self.assertEqual(scores["changes"]["previous.repaired->candidate.repaired.css"],
                         dict(changed=2, gained=2, lost=0, new_nonempty=1, status_changed=1))

    def test_reject_changes(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            json.loads('{"results":1,"results":2}', object_pairs_hook=literal.unique_keys)
        report = sample_report()
        report["summary"]["total"] = 39.0
        with self.assertRaisesRegex(ValueError, "summary"):
            literal.verify(report)
        report = sample_report()
        report["results"]["lxml"][0] = []
        with self.assertRaisesRegex(ValueError, "source data"):
            literal.verify(report)
        report["fixtures"][0]["expected"] = []
        with self.assertRaisesRegex(ValueError, "fixtures"):
            literal.verify(report)

    def test_reject_malformed_runs_even_with_updated_digest(self):
        for value in (["error"] * 39, [[0]] * 39, [[]] * 38):
            report = sample_report()
            report["results"]["cheerio"] = value
            source = {k: report[k] for k in ("builds", "versions", "fixtures", "results")}
            report["sha256"] = sha256(sections.encoded(source)).hexdigest()
            with self.assertRaises(ValueError):
                literal.verify(report)


if __name__ == "__main__":
    unittest.main()
