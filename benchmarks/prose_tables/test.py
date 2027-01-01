"""Offline stdlib tests for the synthetic table benchmark."""

import json
import sys
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run


class Tables(unittest.TestCase):
    def test_fixtures(self):
        pages = run.fixtures()
        for name, cells in zip(pages, (154, 19372, 12, 6, 0), strict=True):
            case = pages[name]
            self.assertEqual(len(case.markers), cells)
            self.assertTrue(case.markers.isdisjoint(run.tokens(run.LEAD + " " + run.TAIL)))
            self.assertEqual(sum(w in case.markers for w in case.words), cells)

    def test_reordered_cells_and_duplicate(self):
        case = run.page(3, linked=True)
        words = case.words.copy()
        i = words.index("site001")
        j = words.index("site002")
        words[i], words[j] = words[j], words[i]
        row = run.counts(case, "output", "ok", words, set(), [])
        self.assertEqual((row["cells"], row["links"], row["missing_words"]), (6, 0, 0))
        self.assertGreater(row["missing_four"], 0)
        words[i] = words[j]
        row = run.counts(case, "output", "ok", words, set(), [])
        self.assertEqual((row["cells"], row["missing_words"], row["extra_words"]), (5, 1, 1))

    def test_bad_reply(self):
        empty = b'{"ok":false,"markdown":""}\n'
        for code, data in [(0, empty), (1, empty * 2), (1, b'{"ok":false}'),
                           (1, b'{"ok":true,"markdown":""}')]:
            with self.assertRaises(ValueError):
                run.decode(CompletedProcess([], code, data), 1)

    def test_report(self):
        case = run.page(3)
        row = run.counts(case, "sample", "ok", case.words, set(), case.heads)
        pages = {"small": case}
        rows = {"small": {k: row.copy() for k in run.READERS}}
        build = dict(version="spider 0.0.0", sha256="f" * 64, exit=0)
        builds = {"before": build, "after": build}
        saved = run.report(pages, builds, rows)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            path.write_text(json.dumps(saved))
            self.assertEqual(saved, run.verify(path, pages))
            saved["expected"]["small"]["words"] += 1
            path.write_text(json.dumps(saved))
            with self.assertRaisesRegex(ValueError, "report changed"):
                run.verify(path, pages)
        for change in (dict(cells=13), dict(cells=True), dict(extra_four=1),
                       dict(links=1), dict(status="empty")):
            rows["small"]["after"] = {**row, **change}
            with self.assertRaises(ValueError):
                run.report(pages, builds, rows)


if __name__ == "__main__":
    unittest.main()
