"""Synthetic checks. Add --markdown for lxml and the pinned Markdown renderer."""

import json
import multiprocessing
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment as ex

MARKDOWN = "--markdown" in sys.argv
if MARKDOWN:
    sys.argv.remove("--markdown")


def row(site):
    return [site, "h", "clean", "region", "digest", 4, "en", "Other", "unknown"]


class Statistics(unittest.TestCase):
    def setUp(self):
        self.cohort = {k: row(site) for k, site in zip(("x", "y", "z"), ("a", "a", "b"), strict=True)}
        self.ok = [4, 4, 1, "ok", ex.digest("one two three four")]
        self.blank = [0, 0, 0, "empty", ex.digest("")]
        self.rows = {
            key: {
                "candidate": self.blank if key == "z" else self.ok,
                "previous": self.blank,
                "trafilatura": self.ok if key == "z" else self.blank,
            }
            for key in self.cohort
        }

    def test_equal_sites_are_primary(self):
        data = ex.report(self.rows, self.cohort, b"frozen")
        scores = data["summary"]
        contrast = scores["paired"]["candidate_minus_trafilatura"]
        self.assertEqual(contrast["site_difference"], 0)
        self.assertEqual(contrast["page_difference"], 1 / 3)
        self.assertEqual(contrast["paired95"], [-1, 1])
        candidate = scores["readers"]["candidate"]
        self.assertEqual(candidate["site_four"], 0.5)
        self.assertEqual(candidate["language"]["en"]["sites"], 2)
        self.assertEqual(candidate["style"]["Other"]["pages"], 3)
        self.assertEqual(candidate["level"]["unknown"]["statuses"]["empty"], 1)
        reverse = ex.report(dict(reversed(self.rows.items())), self.cohort, b"frozen")
        self.assertNotEqual(reverse["order_sha256"], data["order_sha256"])
        self.assertEqual(reverse["summary"], scores)

    def test_bad_measurements(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            json.loads('{"key":1,"key":2}', object_pairs_hook=ex.unique)
        with self.assertRaisesRegex(ValueError, "missing"):
            ex.summarize({"x": self.rows["x"]}, self.cohort)
        for value in (
            [1, 1, 1, "ok", ex.digest("x")],
            [0, 0, 0, "ok", ex.digest("")],
            [4, 4, 1, "error", ex.digest("")],
            [4, 4, 1, "ok", "bad"],
        ):
            self.rows["x"]["candidate"] = value
            with self.assertRaises(ValueError):
                ex.summarize(self.rows, self.cohort)

    def test_report_rejects_changed_output_digests(self):
        frozen = b"freeze"
        report = ex.report(self.rows, self.cohort, frozen)
        ex.verify(report, self.cohort, frozen)
        report["rows"]["x"]["candidate"][4] = ex.digest("other contents")
        with self.assertRaisesRegex(ValueError, "drift"):
            ex.verify(report, self.cohort, frozen)

    def test_freeze_checks_files_and_binaries(self):
        plan = {"membership": "fixed"}
        hashes = {
            key: {field: ex.digest(key + field) for field in ["archive", "binary", "checksums"]}
            for key in ex.RELEASES
        }
        with TemporaryDirectory() as tmp, patch.object(ex, "FROZEN", Path(tmp) / "freeze.json"):
            ex.FROZEN.write_text(json.dumps({"protocol": plan, "sha256": hashes}))
            self.assertEqual(ex.check_freeze(plan)[1], hashes)
            with self.assertRaisesRegex(ValueError, "drift"):
                ex.check_freeze({})
            hashes["previous"] = hashes["candidate"]
            ex.FROZEN.write_text(json.dumps({"protocol": plan, "sha256": hashes}))
            with self.assertRaisesRegex(ValueError, "same"):
                ex.check_freeze(plan)


@unittest.skipUnless(sys.platform == "linux", "Linux fork required")
class Reader(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "page.html"
        self.path.write_text("<p>Café</p>")

    def observe(self, extract):
        return ex.observe("trafilatura", {}, extract, self.path, ["café"], None)

    def test_fresh_child_and_large_output(self):
        parent = os.getpid()

        def extract(source, **options):
            if os.getpid() == parent or source != "<p>Café</p>":
                raise ValueError("wrong work")
            if options != {"output_format": "markdown", "include_comments": False}:
                raise ValueError("wrong flags")
            return "猫" * 100000

        self.assertEqual(ex.peer(extract, self.path), "猫" * 100000)
        self.assertEqual(self.observe(lambda *_a, **_k: None)[3], "empty")
        self.assertEqual(self.observe(lambda *_a, **_k: "Café")[:4], [1, 1, 0, "ok"])

    def test_timeout_and_error_cleanup(self):
        prior = multiprocessing.active_children()
        with patch.object(ex, "TIMEOUT", 0.05):
            self.assertEqual(self.observe(lambda *_a, **_k: time.sleep(10))[3], "timeout")
        self.assertEqual(self.observe(lambda *_a, **_k: os._exit(1))[3], "error")
        self.assertEqual(multiprocessing.active_children(), prior)

    def test_cli_command_and_failures(self):
        for rc, stdout, expected in (
            (1, b"", "empty"),
            (1, b"text", "error"),
            (0, b"\xff", "error"),
            (2, b"", "error"),
        ):
            result = subprocess.CompletedProcess([], rc, stdout)
            with patch.object(subprocess, "run", return_value=result) as cli:
                record = ex.observe("candidate", {"candidate": "spider"}, None, self.path, ["café"], None)
                self.assertEqual(record[:4], [0, 0, 0, expected])
                self.assertEqual(
                    cli.call_args.args[0], ["spider", "markdown", self.path, "--main", "--large-file"]
                )
                self.assertEqual(cli.call_args.kwargs["timeout"], 30)

    @unittest.skipUnless(MARKDOWN, "add --markdown with pinned dependencies")
    def test_shared_projection(self):
        import screen

        item = {"html": '<p cc-select="true">A <strong>test</strong></p>', "main_html": "<p>A test</p>"}
        clean = screen.scrub(screen.parse(item["html"]))
        gold = ["a", "test"]
        data = {
            "retained": {
                "k": [
                    "site",
                    ex.digest(item["html"]),
                    ex.digest(clean),
                    ex.digest(item["main_html"]),
                    ex.commitment(gold),
                    2,
                ]
            },
            "excluded": {"e": ["old"]},
        }
        with patch.object(screen, "pages", return_value=[("e", {}), ("k", item)]):
            self.assertEqual(list(ex.inputs(None, data)), [("k", clean, gold)])
            item["main_html"] = "<p>Wrong text</p>"
            with self.assertRaisesRegex(ValueError, "drift"):
                list(ex.inputs(None, data))
        record = ex.observe(
            "trafilatura", {}, lambda *_a, **_k: "A [test](/hidden)", self.path, gold, ex.engine()
        )
        self.assertEqual(record[:4], [2, 2, 0, "ok"])


if __name__ == "__main__":
    unittest.main()
