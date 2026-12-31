"""Synthetic DAnIEL prose checks. No corpus, reader or third-party modules."""

import copy
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prose
from prose import digest


def fixture():
    cohort = {k: ["lang", site, None, None, 4] for k, site in zip("abc", "112")}
    blank = [0, 0, 0, "empty", digest("")]
    ok = [4, 4, 1, "ok", digest("one two three four")]
    error = [0, 0, 0, "error", digest("")]
    old = {
        key: {"candidate": blank, "previous": ok, "trafilatura": ok}
        for key in cohort
    }
    rows = {
        "a": {"text": blank, "markdown": ok},
        "b": {"text": error, "markdown": ok},
        "c": {"text": ok, "markdown": blank},
    }
    return rows, cohort, old


class Scores(unittest.TestCase):
    def test_paired_sites(self):
        result = prose.summarize(*fixture())
        text = result["readers"]["text"]
        self.assertEqual(text["statuses"], {"ok": 1, "empty": 1, "error": 1, "timeout": 0})
        self.assertEqual(text["site_f1"], 0.5)
        self.assertEqual(text["page_four"], 1 / 3)
        self.assertEqual(result["readers"]["markdown"]["page_f1"], 2 / 3)
        delta = result["paired"]["text_minus_article"]
        self.assertEqual(delta["paired95"], [0, 1])
        self.assertEqual(delta["site_difference"], 0.5)
        self.assertEqual((delta["better"], delta["tied"], delta["worse"]), (1, 2, 0))
        peer = result["paired"]["markdown_minus_trafilatura"]
        self.assertEqual(peer["paired95"], [-1, 0])
        self.assertEqual(peer["statuses"], {"ok -> empty": 1, "ok -> ok": 2})

    def test_invalid_rows(self):
        rows, cohort, old = fixture()
        for bad in ({"b": rows["b"]}, dict(reversed(rows.items())), {**rows, "a": {}}):
            with self.assertRaises(ValueError):
                prose.summarize(bad, cohort, old)
        for bad in ([1, 1, 1, "ok", digest("a")], [0, 0, 0, "ok", digest("")],
                    [1, 0, 0, "timeout", digest("")], [0, 0, 0, "error", "bad"]):
            rows["a"]["text"] = bad
            with self.assertRaises(ValueError):
                prose.summarize(rows, cohort, old)

    def test_verify_includes_prediction_digests(self):
        rows, cohort, old = fixture()
        saved = prose.report("spider 0.39.0", digest("binary"), rows, cohort, old)
        prose.verify(saved, cohort, old)
        altered = copy.deepcopy(saved)
        altered["rows"]["c"]["text"][4] = digest("One TWO three four")
        with self.assertRaises(ValueError):
            prose.verify(altered, cohort, old)
        saved["summary"]["readers"]["text"]["site_f1"] = 1
        with self.assertRaises(ValueError):
            prose.verify(saved, cohort, old)


class Observe(unittest.TestCase):
    @patch("prose.subprocess.check_output")
    @patch("prose.first.load_pages", side_effect=ValueError("raw page drift"))
    @patch("prose.projection")
    def test_archive_drift_prevents_reader_call(self, projection, pages, cli):
        with self.assertRaisesRegex(ValueError, "raw page drift"):
            prose.measure(None, None, {})
        cli.assert_not_called()

    @patch("prose.subprocess.run")
    def test_statuses(self, run):
        for rc, output, status in (
            (0, b" ", "empty"), (1, b"", "empty"), (1, b"x", "error"),
            (2, b"", "error"), (0, b"\xff", "error"),
        ):
            run.return_value = subprocess.CompletedProcess([], rc, output)
            obs = prose.observe("exe", "page", "text", ["x"], None)
            self.assertEqual(obs, [0, 0, 0, status, digest("")])
        run.side_effect = subprocess.TimeoutExpired([], 30)
        self.assertEqual(prose.observe("exe", "page", "markdown", ["x"], None)[3], "timeout")

    @patch("webmain.run.plain")
    @patch("prose.subprocess.run")
    def test_markdown_projection(self, run, plain):
        value = "[word](target)\n"
        run.return_value = subprocess.CompletedProcess([], 0, value.encode())
        plain.return_value = "word"
        text = prose.observe("exe", "page", "text", ["word"], None)
        self.assertEqual(run.call_args.args[0], ["exe", "prose", "page", "--large-file"])
        self.assertEqual(text, [2, 1, 0, "ok", digest(value)])
        md = prose.observe("exe", "page", "markdown", ["word"], True)
        self.assertEqual(run.call_args.args[0], ["exe", "prose", "page", "--large-file", "--markdown"])
        self.assertEqual(md, [1, 1, 0, "ok", digest(value)])
        plain.side_effect = ValueError("projection failed")
        self.assertEqual(prose.observe("exe", "page", "markdown", ["word"], True)[3], "error")


if __name__ == "__main__":
    unittest.main()
