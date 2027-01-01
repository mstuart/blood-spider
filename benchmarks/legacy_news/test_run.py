"""Synthetic checks. Add --markdown with the pinned comparison dependencies."""

import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legacy_news import run

MARKDOWN = "--markdown" in sys.argv
if MARKDOWN:
    sys.argv.remove("--markdown")


class Scores(unittest.TestCase):
    def setUp(self):
        self.cohort = {k: [site, "", "", "", "", 4, 8] for k, site in zip("xyz", "aab", strict=True)}
        ok = [4, 4, 1, "ok", run.digest("one two three four")]
        empty = [0, 0, 0, "empty", run.digest("")]
        self.rows = {
            "x": {"spider": ok, "trafilatura": empty},
            "y": {"spider": ok, "trafilatura": [0, 0, 0, "no_tokens", run.digest("---")]},
            "z": {"spider": empty, "trafilatura": ok},
        }

    def test_site_weight_and_pairing(self):
        scores = run.summarize(self.rows, self.cohort)
        self.assertEqual(scores["readers"]["spider"]["word_f1"], {"site_mean": 0.5, "page_mean": 2 / 3})
        self.assertEqual(scores["readers"]["trafilatura"]["zero_tokens"], 2)
        for metric in ("word_f1", "four_f1"):
            self.assertEqual(
                scores["spider_minus_trafilatura"][metric],
                {
                    "site_difference": 0,
                    "paired95": [-1, 1],
                    "page_difference": 1 / 3,
                    "better": 2,
                    "tied": 0,
                    "worse": 1,
                },
            )
        self.assertEqual(scores, run.summarize(dict(reversed(self.rows.items())), self.cohort))
        self.rows["x"]["trafilatura"] = [4, 4, 0, "ok", run.digest("two one three four")]
        paired = run.summarize(self.rows, self.cohort)["spider_minus_trafilatura"]
        self.assertEqual(paired["word_f1"]["tied"], 1)
        self.assertEqual(paired["four_f1"]["tied"], 0)

    def test_invalid_records(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            run.summarize({"x": self.rows["x"]}, self.cohort)
        for row in (
            [4, 5, 0, "ok", run.digest("v")],
            [4, 3, 1, "ok", run.digest("v")],
            [4, True, 0, "ok", run.digest("v")],
            [4, 1, 0, "error", run.digest("")],
            [0, 0, 0, "ok", run.digest("v")],
            [0, 0, 0, "no_tokens", run.digest("")],
            [0, 0, 0, "timeout", "invalid"],
        ):
            with self.subTest(row=row), self.assertRaises(ValueError):
                run.validate(row, 4)

    def test_arithmetic_and_digest_verification(self):
        report = run.report(self.rows, self.cohort, b"fixed")
        raw = run.encode(report)
        self.assertEqual(run.verify(raw, self.cohort, b"fixed"), report)
        with self.assertRaisesRegex(ValueError, "drift"):
            run.verify(raw, self.cohort, b"changed")
        with self.assertRaisesRegex(ValueError, "drift"):
            run.verify(raw.replace(b'"sites": 2', b'"sites": 3'), self.cohort, b"fixed")
        self.rows["x"]["spider"][4] = run.digest("changed")
        with self.assertRaisesRegex(ValueError, "drift"):
            run.verify(run.encode(report), self.cohort, b"fixed")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            run.verify(b'{"rows": {}, "rows": {}}', self.cohort, b"fixed")


class Readers(unittest.TestCase):
    def spider(self):
        return run.observe("spider", "binary", None, "page.html", ["word"], None)

    def test_command_and_status(self):
        for status, text, expected in (
            (1, b"", "empty"),
            (2, b"", "error"),
            (1, b"content", "error"),
            (0, b"\xff", "error"),
            (0, b"\n", "empty"),
            (0, b"---", "no_tokens"),
            (0, b"word", "ok"),
        ):
            with patch.object(
                subprocess, "run", return_value=subprocess.CompletedProcess([], status, text)
            ) as cli:
                self.assertEqual(self.spider()[3], expected)
                self.assertEqual(
                    cli.call_args.args[0], ["binary", "prose", "page.html", "--markdown", "--large-file"]
                )
                self.assertEqual(cli.call_args.kwargs["timeout"], 30)
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("binary", 30)):
            self.assertEqual(self.spider()[3], "timeout")
        with (
            patch.object(subprocess, "run", side_effect=FileNotFoundError),
            self.assertRaises(FileNotFoundError),
        ):
            self.spider()

    @unittest.skipUnless(MARKDOWN, "add --markdown for the synthetic end-to-end run")
    def test_private_report_and_public_summary(self):
        from legacy_news import corpus, screen

        key = run.digest("synthetic")
        text = "café bears fruit here " * 12
        source = f"<p>{text}</p>"
        url = "https://example.org/news"
        page = (key, url, source.encode(), source, text)
        retained = {key: screen.record(screen.site_for(url), page[2], page[2], text, screen.tokens(text))}
        data = {
            "retained": retained,
            "excluded": {},
            "summary": screen.summary(retained, {}),
            "audit": run.digest(Path(screen.__file__).read_bytes()),
            "columns": screen.COLUMNS,
            "commitment": run.commitment(retained),
            "order": run.commitment([key]),
        }
        parent = os.getpid()

        def extract(html, **kwargs):
            if (
                parent == os.getpid()
                or html != source
                or kwargs != {"output_format": "markdown", "include_comments": False}
            ):
                raise ValueError("unexpected peer invocation")
            return text

        def command(argv, **kwargs):
            self.assertEqual(argv[2].read_bytes(), source.encode())
            return subprocess.CompletedProcess(argv, 0, ("[" + text.strip() + "](hidden)").encode())

        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            manifest = path / "private.json"
            report = path / "report.json"
            frozen = path / "freeze.json"
            manifest.write_bytes(run.encode(data))

            def invoke(action, *args):
                argv = ["runner", "--manifest", str(manifest), action, *map(str, args)]
                with (
                    patch.object(sys, "argv", argv),
                    patch.object(sys, "stdout", io.TextIOWrapper(io.BytesIO())) as out,
                ):
                    run.main()
                    return out.buffer.getvalue()

            live = ["--source", path / "archive", "--binary", manifest]
            with (
                patch.object(run, "FROZEN", frozen),
                patch.object(run, "BINARY", run.digest(manifest.read_bytes())),
                patch.object(corpus, "COUNT", 1),
                patch.object(corpus, "pages", return_value=[page]),
                patch.object(subprocess, "check_output", return_value="spider 0.58.0"),
                patch.object(subprocess, "run", side_effect=command),
                patch("trafilatura.extract", extract),
            ):
                frozen.write_bytes(invoke("--select"))
                public = invoke("--measure", report, *live)
                self.assertEqual(public, invoke("--verify", report))
                self.assertEqual(public, invoke("--replay", report, *live))
                with self.assertRaisesRegex(ValueError, "new report"):
                    invoke("--measure", report, *live)
                with (
                    patch.object(run.experiment, "peer", return_value="changed"),
                    self.assertRaisesRegex(ValueError, "output digest"),
                ):
                    invoke("--replay", report, *live)
                manifest.write_bytes(manifest.read_bytes() + b" ")
                with self.assertRaisesRegex(ValueError, "freeze drift"):
                    invoke("--verify", report)
            self.assertEqual(report.stat().st_mode & 0o077, 0)
            self.assertNotIn(key.encode(), public + frozen.read_bytes())
            self.assertNotIn(b"fruit", report.read_bytes())
            self.assertNotIn(url.encode(), report.read_bytes())
            self.assertEqual(json.loads(public)["report_sha256"], run.digest(report.read_bytes()))
            for reader in json.loads(public)["readers"].values():
                self.assertEqual(reader["word_f1"]["site_mean"], 1.0)


if __name__ == "__main__":
    unittest.main()
