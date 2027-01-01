"""Check the office benchmark scorer and offline verifier with synthetic observations."""

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run


def observations():
    builds = {
        "before": {"version": "1.0.0", "source_sha256": run.BASELINE},
        "after": {"version": "1.1.0", "source_sha256": "a" * 64},
    }
    cells = {
        key: [text, *(run.LITERAL if kind == "literal" else run.CACHED)]
        for key, (text, kind) in run.SHEET.items()
    }
    expected = {"ranges": run.RANGES, "cells": run.SHEET}
    word = dict.fromkeys([*run.SPIDERS, "pandoc", "python-docx"], run.WORD)
    result = run.report(builds, word, dict.fromkeys(run.SPIDERS, cells), expected)
    # Separate each reader's observations from the expected values.
    return json.loads(run.canonical(result))


class OfficeValues(unittest.TestCase):
    def test_word_values(self):
        rows = deepcopy(run.WORD)
        rows[1][1] = "10⁻¹m²"
        rows[2][1] = "10+2 m²"
        rows[3][2] = "C3H8"
        rows[4][3] = "1044mm"
        self.assertEqual(run.score_word(rows), {"Scale": 11, "Compound": 11, "Tolerance": 11, "Control": 12})

    def test_sheet_values_and_evidence(self):
        cells = observations()["xlsx"]["after"]
        cells["Orders!B4"] = ["0", *run.LITERAL]
        cells["Control!B4"] = ["0", *run.CACHED]
        cells["Orders!C7"][0] = "0"
        cells["Orders!D5"][2] = run.LITERAL[1]
        self.assertEqual(run.score_sheet(cells), {"array": 7, "formula": 0, "literal": 7})

    def test_duplicate_positions(self):
        word = {"table": 1, "row": 2, "column": 3, "text": "CH₄"}
        sheet = {"sheet": "Orders", "cell": "A4", "text": "0", "confidence": 55, "reason": run.CACHED[1]}
        with self.assertRaisesRegex(ValueError, "duplicate"):
            run.word_rows([word, word])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            run.sheet_cells([sheet, sheet])

    def test_verify(self):
        report = observations()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.json"
            path.write_bytes(run.canonical(report))
            self.assertEqual(run.verify(path), report)
            path.write_bytes(b'{"docx":{},"docx":{}}')
            with self.assertRaisesRegex(ValueError, "duplicate"):
                run.verify(path)
            # Whitespace leaves the score unchanged. A changed observation still breaks integrity.
            report["docx"]["before"][1][1] = "10⁻¹m²"
            path.write_bytes(run.canonical(report))
            with self.assertRaises(ValueError):
                run.verify(path)

    def test_even_with_new_checksum(self):
        edits = [
            lambda r: r["docx"]["after"].pop(),
            lambda r: r["docx"]["pandoc"][1].__setitem__(0, "Batch-2"),
            lambda r: r["docx"].pop("python-docx"),
            lambda r: r["xlsx"]["before"].pop("Orders!B7"),
            lambda r: r["xlsx"]["after"]["Orders!B7"].__setitem__(1, 85),
            lambda r: r["openpyxl"]["ranges"]["Orders"].update(A4="A4:C6"),
            lambda r: r["expected_docx"].pop(),
            lambda r: r["scores"]["xlsx"]["before"].update(formula=True),
            lambda r: r["parts_sha256"].clear(),
            lambda r: r["builds"]["before"].update(source_sha256="b" * 64),
            lambda r: r["packages"].update(openpyxl="0"),
        ]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.json"
            for i, edit in enumerate(edits):
                with self.subTest(edit=i):
                    result = observations()
                    edit(result)
                    del result["report_sha256"]
                    result["report_sha256"] = run.digest(run.canonical(result))
                    path.write_bytes(run.canonical(result))
                    with self.assertRaises(ValueError):
                        run.verify(path)


if __name__ == "__main__":
    unittest.main()
