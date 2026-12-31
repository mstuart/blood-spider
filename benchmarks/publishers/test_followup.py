"""Exercise the development comparison without readers, packages or corpus files."""

import io
import json
import subprocess
import sys
import tarfile
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from publishers import followup as run
from webmain.run import digest

EXACT = [4, 4, 1, "ok", digest("a b c d")]
EMPTY = [0, 0, 0, "empty", digest("")]


class Native(unittest.TestCase):
    def test_commands_and_statuses(self):
        for mode, flags in (("article", ["--text"]), ("markdown", ["--main", "--large-file"])):
            for code, output, err, status in [
                (0, b"a b c d", b"", "ok"), (1, b"", b"", "empty"), (0, b" \n", b"", "empty"),
                (2, b"", b"spider: expected a regular file of at most 2097152 bytes\n", "size"),
                (2, b"discard", b"", "error"), (1, b"discard", b"", "error"), (0, b"\xff", b"", "error"),
            ]:
                proc = subprocess.CompletedProcess([], code, stdout=output, stderr=err)
                with patch.object(subprocess, "run", return_value=proc) as call:
                    self.assertEqual(run.observe("cli", mode, "file"), (status, output))
                    call.assert_called_once_with(["cli", mode, "file", *flags], capture_output=True, timeout=30)
        timeout = subprocess.TimeoutExpired("cli", 30, output=b"partial")
        with patch.object(subprocess, "run", side_effect=timeout):
            self.assertEqual(run.observe("cli", "markdown", "file"), ("timeout", b"partial"))

    def test_projection_and_output_digests(self):
        words = ["a", "b", "c", "d"]
        self.assertEqual(run.score(words, "ok", b"a b c d", None), EXACT)
        self.assertEqual(run.score(words, "error", b"partial", None), [0, 0, 0, "error", digest("partial")])
        with patch("webmain.run.plain", return_value="a b c d") as render:
            self.assertEqual(run.score(words, "ok", b"raw", "md"), [4, 4, 1, "ok", digest("raw")])
            render.assert_called_once_with("raw", "md")
            render.side_effect = ValueError()
            self.assertEqual(run.score(words, "ok", b"raw", "md"), [0, 0, 0, "projection_error", digest("raw")])

    def test_check_input_before_replay_and_compare_raw_output(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.html"
            source = Path(tmp) / "sample.tar.gz"
            key = digest("html/f.html")
            with tarfile.open(source, "w:gz") as archive:
                entry = tarfile.TarInfo(f"article-extraction-dataset-{run.compare.REVISION}/html/f.html")
                entry.size = 4
                archive.addfile(entry, io.BytesIO(b"html"))
            cohort = {key: ["site", digest("html"), digest("html")]}
            saved = {"rows": {key: {"article": EXACT, "markdown": EMPTY}}}
            with patch.object(run, "observe", side_effect=[("ok", b"a b c d"), ("empty", b"")]):
                run.replay(saved, source, cohort, "cli", path)
                self.assertEqual(path.read_bytes(), b"html")
            for bad in (("ok", b"a b c d\n"), ("error", b"a b c d")):
                with patch.object(run, "observe", return_value=bad), self.assertRaises(ValueError):
                    run.replay(saved, source, cohort, "cli", path)
            cohort[key][2] = digest("changed")
            with self.assertRaises(ValueError):
                run.html_only(source, cohort)


class Verification(unittest.TestCase):
    def setUp(self):
        self.cohort = {k: [site, "", "", "", "", 4] for k, site in (("a", "x"), ("b", "x"), ("c", "y"))}
        self.rows = {k: {"article": EXACT, "markdown": EMPTY} for k in self.cohort}
        self.rows["c"]["article"] = [0, 0, 0, "size", digest("")]
        self.frozen = {k: {"candidate": EXACT, "trafilatura": EMPTY} for k in self.cohort}
        self.saved = run.report(digest("binary"), "spider 0.37.0", self.rows, self.cohort, self.frozen)

    def test_site_weighting_and_contrasts(self):
        article = self.saved["summary"]["article"]
        self.assertEqual(article["page_f1"], 2 / 3)
        self.assertEqual(article["site_f1"], 0.5)
        self.assertEqual(article["statuses"]["size"], 1)
        self.assertEqual(article["zero_tokens"], 1)
        first = article["paired"]["candidate_minus_spider_037_markdown"]
        self.assertEqual(first["site_difference"], -0.5)
        self.assertEqual(first["paired95"], [-1, 0])
        self.assertEqual(first["worse"], 1)
        peer = article["paired"]["candidate_minus_trafilatura_markdown"]
        self.assertEqual(peer["four"]["site_difference"], 0.5)
        self.assertEqual(run.difference(run.column(self.rows, "article"), run.column(self.rows, "markdown"),
                                        self.cohort), peer)

    def test_bad_counts_and_statuses(self):
        for row in ([True, 0, 0], [0, 1, 0], [4, 4, 2], [5, 3, 1], [4, -1, 0]):
            with self.assertRaises(ValueError):
                run.validate([*row, "ok", digest("value")], 4)
        for status, output in (("bad", digest("x")), ("error", digest("")), ("ok", digest("")), ("ok", "x")):
            with self.assertRaises(ValueError):
                run.validate([1, 0, 0, status, output], 4)

    def test_report_drift(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "report"
            path.write_text(json.dumps(self.saved))
            self.assertEqual(run.verify(path, self.cohort, self.frozen), self.saved)
            for mutate in (
                lambda r: r["rows"].pop("a"),
                lambda r: r["rows"]["a"].pop("article"),
                lambda r: r["rows"].update(a=r["rows"].pop("a")),
                lambda r: r["rows"]["a"]["article"].__setitem__(4, digest("changed")),
                lambda r: r["summary"]["article"].update(site_f1=0),
                lambda r: r.update(binary_sha256=digest("changed")),
                lambda r: r.update(results_sha256=digest("changed")),
                lambda r: r.update(extra=True),
            ):
                changed = deepcopy(self.saved)
                mutate(changed)
                path.write_text(json.dumps(changed))
                with self.assertRaises(ValueError):
                    run.verify(path, self.cohort, self.frozen)
            path.write_text('{"x": 1, "x": 2}')
            with self.assertRaisesRegex(ValueError, "duplicate"):
                run.verify(path, self.cohort, self.frozen)


if __name__ == "__main__":
    unittest.main()
