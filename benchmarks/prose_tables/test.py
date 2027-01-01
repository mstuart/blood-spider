"""Offline stdlib tests for the synthetic table benchmark."""

import json
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run


class Tables(unittest.TestCase):
    def test_fixtures(self):
        pages = run.fixtures()
        for name, cells in zip(pages, (154, 19372, 12, 6, 0, 48, 0), strict=True):
            case = pages[name]
            self.assertEqual(len(case.markers), cells)
            self.assertTrue(case.markers.isdisjoint(run.tokens(run.LEAD + " " + run.TAIL)))
            self.assertEqual(sum(w in case.markers for w in case.words), cells)
            self.assertEqual((len(case.body) + 1) * len(case.heads), cells)

    def test_swapped_readings(self):
        case = run.page(3, linked=True)
        header = [(head, ()) for head in case.heads]
        body = [row.copy() for row in case.body]
        words = case.words.copy()

        def score():
            row = run.counts(case, "sample", "ok", words, case.links, case.heads, header, body)
            run.validate(case, row, True)
            return row

        self.assertTrue(score()["exact_table"])
        i, j = words.index("1001"), words.index("1002")
        words[i], words[j] = words[j], words[i]
        body[0][1], body[1][1] = body[1][1], body[0][1]
        swapped = score()
        self.assertEqual((swapped["missing_four"], swapped["extra_four"]), (0, 0))
        self.assertEqual((swapped["cells"], swapped["links"], swapped["exact_rows"]), (6, 2, 0))
        self.assertFalse(swapped["ordered_words"])
        self.assertFalse(swapped["exact_table"])

    def test_cell_boundaries(self):
        case = run.page(3)
        header = [(head, ()) for head in case.heads]
        body = [row.copy() for row in case.body]
        body[0][:2] = [("10004 10005", ()), ("", ())]
        row = run.counts(case, "sample", "ok", case.words, set(), case.heads, header, body)
        run.validate(case, row, True)
        self.assertTrue(row["ordered_words"])
        self.assertEqual(row["exact_rows"], 1)
        self.assertFalse(row["exact_table"])

    @unittest.skipUnless(find_spec("markdown_it") and find_spec("lxml"), "optional Markdown parser")
    def test_rendered_rows(self):
        case = run.page(3, linked=True)
        parser = run.engine()
        grid = ("| Station | Reading |\n| --- | --- |\n"
                "| [Site001](https://example.invalid/stations/1) | Morning observers recorded 1001 metres of visibility. |\n"
                "| [Site002](https://example.invalid/stations/2) | Morning observers recorded 1002 metres of visibility. |\n")

        def score(table):
            md = f"{run.LEAD}\n\n{table}\n\n{run.TAIL}"
            row = run.score(case, md, "ok", parser)
            run.validate(case, row, True)
            return row

        good = score(grid)
        self.assertTrue(good["ordered_words"] and good["exact_table"])
        self.assertEqual(good["exact_rows"], 2)
        for table, exact, ordered in [
            (grid.replace("1001", "x").replace("1002", "1001").replace(" x ", " 1002 "), 0, False),
            (grid.replace("stations/1", "stations/2"), 1, True),
            (grid.replace(" | Morning", " Morning").replace("visibility. |", "visibility. | |"), 0, True),
            (grid + "| | |\n", 2, True),
            (grid + "\n" + grid, 0, False),
            (grid.replace("| --- | --- |\n", ""), 0, True),
        ]:
            with self.subTest(table=table):
                row = score(table)
                self.assertEqual((row["exact_rows"], row["ordered_words"]), (exact, ordered))
                self.assertFalse(row["exact_table"])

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
                       dict(links=1), dict(status="empty"), dict(exact_rows=True), dict(exact_rows=3),
                       dict(exact_table=True), dict(ordered_words=1), dict(missing_four=1, extra_four=1)):
            rows["small"]["after"] = {**row, **change}
            with self.assertRaises(ValueError):
                run.report(pages, builds, rows)


if __name__ == "__main__":
    unittest.main()
