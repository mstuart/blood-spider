"""Offline checks for the associations fixtures, answer key, and scorer."""

import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixtures import ROUTES, fixtures, keyed
from run import ARCHIVE, METHODS, MODES, check_candidate, fixture_digest, score, summarize, unique, verify


class Associations(unittest.TestCase):
    def test_workload(self):
        cases = list(fixtures())
        self.assertEqual(len(cases), 32)
        self.assertEqual(len({(kind, name) for kind, name, _ in cases}), 32)
        self.assertEqual(sum(len(expected) for _, _, (_, expected) in cases), 294)
        self.assertEqual(sum(expected.count(None) for _, _, (_, expected) in cases), 72)
        layouts = set()
        for kind, name, (html, expected) in cases:
            with self.subTest(kind=kind, name=name):
                self.assertEqual(keyed(kind, html), expected)
                if kind == "table" and name.startswith("same-ids-"):
                    root = ET.fromstring(html)
                    order = tuple(cell.get("headers").split()[-1] for cell in root.findall("./tbody/tr[1]/td"))
                    layouts.add(order)
                    self.assertEqual(set(order), {"c0", "c1", "c2", "c3"})
        self.assertEqual(len(layouts), 8)

    def test_reused_label_ids(self):
        cases = {name: ET.fromstring(html) for kind, name, (html, _) in fixtures() if kind == "aria"}
        for route in ROUTES:
            query = f"./section[@data-key='{route}']"
            old, updated = [cases[name].find(query) for name in ("stable", "reused-both")]
            self.assertEqual(old.find("b").attrib, updated.find("b").attrib)
            self.assertNotEqual(old.find("b").text, updated.find("b").text)
            self.assertEqual([s.text for s in updated.findall("span")], ["Child", "Tax"])

    def test_scoring(self):
        self.assertEqual(score([1, None, None, 4, 7], [1, 2, None, None, 5]),
                         dict(correct=1, wrong=2, wrong_unavailable=1, withheld=2, withheld_valid=1))
        with self.assertRaises(ValueError):
            score([True], [1])
        with self.assertRaises(ValueError):
            score([], [1])

    def test_archived_relationships(self):
        report = json.loads(ARCHIVE.read_text(encoding="utf-8"), object_pairs_hook=unique)
        verify(report)
        for name, row in report["cases"].items():
            with self.subTest(name=name):
                for mode in ("current.strict", "current.recover"):
                    self.assertEqual(score(row[mode], row["expected"])["wrong"], 0)
                if name.startswith(("table/same-ids-", "table/new-ids-")):
                    self.assertEqual(row["current.recover"], row["expected"])

    @patch("run.reader")
    def test_candidate(self, read):
        report = json.loads(ARCHIVE.read_text(encoding="utf-8"), object_pairs_hook=unique)
        report["builds"]["current"]["version"] = "spider 0.15.0"
        for row in report["cases"].values():
            row["current.recover"] = row["expected"]
        report["summary"] = summarize(report["cases"])
        read.return_value = {
            name: {mode: list(row[f"current.{mode}"]) for mode in MODES}
            for name, row in report["cases"].items()
        }
        # A directory stands in for the binary. Only reader should inspect its contents.
        binary = ARCHIVE.parent
        summary = check_candidate(binary, report)
        read.assert_called_once_with(binary)
        self.assertEqual(summary["current.recover"]["correct"], 222)
        self.assertEqual(summary["current.strict"], report["summary"]["current.strict"])
        for mode in MODES:
            with self.subTest(mode=mode):
                values = read.return_value["aria/stable"][mode]
                previous = values[0]
                values[0] = None
                with self.assertRaisesRegex(ValueError, f"aria/stable .*{mode}"):
                    check_candidate(binary, report)
                values[0] = previous

    def test_verifier(self):
        cases = {f"{kind}/{name}": {key: list(expected) for key in [*METHODS, "expected"]}
                 for kind, name, (_, expected) in fixtures()}
        builds = {name: dict(version="spider 0.14.0", sha256=symbol * 64)
                  for name, symbol in (("old", "a"), ("current", "b"))}
        report = dict(fixtures_sha256=fixture_digest(), builds=builds, summary=summarize(cases), cases=cases)
        verify(report)
        cases["table/renamed"]["current.strict"][0] = 123
        with self.assertRaisesRegex(ValueError, "summary"):
            verify(report)
        del cases["aria/removed"]
        with self.assertRaisesRegex(ValueError, "missing case"):
            verify(report)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            unique([("a", 1), ("a", 2)])


if __name__ == "__main__":
    unittest.main()
