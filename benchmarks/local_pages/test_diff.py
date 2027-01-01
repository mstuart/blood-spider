"""Exercise the report diff offline with synthetic local_pages reports."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import diff
from compare import PINS
from score import score, summarize


def result(value=0.0, status="ok"):
    return dict(word=value, four=value, status=status)


def report(rows):
    return dict(python="3.12.1", packages=PINS, spider_sha256="a" * 64,
                resolve_streams=False, rows=rows, summary=summarize(rows))


class DiffTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.before = Path(temp.name) / "before.json"
        self.after = Path(temp.name) / "private.json"
        self.rows = []
        for kind in ("article", "mixed"):
            for site, spider in (("a", result(status="empty")), ("a", result()), ("b", result(0.5))):
                key = str(len(self.rows))
                self.rows.append(dict(id=key, kind=kind, site=site, spider=spider, trafilatura=result(),
                                      html_sha256=key * 64, reference_sha256="c" * 64))

    def run_diff(self, after, code):
        self.before.write_text(json.dumps(report(self.rows)), encoding="utf-8")
        self.after.write_bytes(after if isinstance(after, bytes) else json.dumps(after).encode())
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            args = [str(self.before), str(self.after)]
            if code == 2:
                with self.assertRaises(SystemExit) as failure:
                    diff.main(args)
                self.assertEqual(failure.exception.code, 2)
                self.assertEqual(stdout.getvalue(), "")
                self.assertNotIn("private", stderr.getvalue())
                return
            self.assertEqual(diff.main(args), code)
        return json.loads(stdout.getvalue())

    def test_reordered_rows_and_weighting(self):
        rows = deepcopy(self.rows)
        for i in (0, 3):
            rows[i]["spider"] = dict(result(1.0), four=0.0)
            rows[i + 2]["spider"] = result()
        after = dict(report(rows[::-1]), spider_sha256="b" * 64, resolve_streams=True)
        output = self.run_diff(after, 0)
        self.assertEqual(output["before"], dict(spider_sha256="a" * 64, resolve_streams=False))
        self.assertEqual(output["after"], dict(spider_sha256="b" * 64, resolve_streams=True))
        self.assertEqual([r["id"] for r in output["changed"]], ["0", "2", "3", "5"])
        for kind, word, four in (("article", 1/6, -1/6), ("mixed", 0.0, -0.25)):
            group = output["summary"][kind]
            self.assertEqual((group["pages"], group["sites"]), (3, 2))
            self.assertEqual(group["delta"], dict(word=word, four=four, empty=-1, errors=0))
            self.assertEqual(group["paired"]["word"], dict(improvements=1, regressions=1, ties=1))
            self.assertEqual(group["paired"]["four"], dict(improvements=0, regressions=1, ties=2))

    def test_status_only_changes_and_reader_errors(self):
        clean = report(deepcopy(self.rows))
        failed = [dict(self.rows[0], spider=result(status="error")), *self.rows[1:]]
        change, = self.run_diff(report(failed), 1)["changed"]
        self.assertEqual((change["before"]["status"], change["after"]["status"]), ("empty", "error"))
        self.rows = failed
        output = self.run_diff(clean, 1)
        self.assertEqual(output["summary"]["article"]["delta"]["errors"], -1)
        self.rows = clean["rows"]
        self.rows[0]["trafilatura"] = result(status="error")
        self.assertEqual(self.run_diff(report(self.rows), 1)["changed"], [])

    def test_controls_and_membership(self):
        rows = self.rows
        for change in (dict(id="new"), dict(id="1"), dict(site="new"), dict(kind="mixed"),
                       dict(html_sha256="f" * 64), dict(html_sha256="1" * 64), dict(reference_sha256="e" * 64),
                       dict(trafilatura=result(1.0)), dict(trafilatura=result(status="empty"))):
            self.run_diff(report([dict(rows[0], **change), *rows[1:]]), 2)
        self.run_diff(report(rows[1:]), 2)
        self.run_diff(dict(report(rows), python="3.12.2"), 2)
        self.run_diff(dict(report(rows), packages=dict(PINS, lxml="1.0.0")), 2)

    def test_mixed_four_token_overlap(self):
        row = self.rows[3]
        # A rotation can preserve every four-gram but change word counts.
        row["spider"] = score("a b c d a b c", "b c d a b c d", "ok", "mixed")
        self.assertGreater(row["spider"]["four"], row["spider"]["word"])
        self.run_diff(report(self.rows), 0)
        for reader in ("spider", "trafilatura"):
            with self.subTest(reader=reader), patch.dict(row, {reader: dict(result(0.0), four=1.0)}):
                self.run_diff(report(self.rows), 2)

    def test_invalid_reports(self):
        good = report(self.rows)
        duplicate = b'{"python":"private",' + json.dumps(good).encode()[1:]
        for bad in (duplicate, b"\xff", b"private", [], {}, report([]),
                    dict(good, summary={}), dict(good, spider_sha256="private"),
                    dict(good, resolve_streams=1), dict(good, private="private")):
            self.run_diff(bad, 2)
        for change in (dict(site="private/path"), dict(kind="private"), dict(html_sha256="private"),
                       dict(reference_sha256="private"), dict(spider=None), dict(private="private")):
            first = dict(self.rows[0], **change)
            self.run_diff(dict(good, rows=[first, *self.rows[1:]]), 2)
        for bad in (result(-1), result(1.1), result(True), result(float("nan")), result(float("inf")),
                    result(status="private"), result(1, "error"), result(1, "empty")):
            first = dict(self.rows[0], spider=bad)
            self.run_diff(report([first, *self.rows[1:]]), 2)


if __name__ == "__main__":
    unittest.main()
