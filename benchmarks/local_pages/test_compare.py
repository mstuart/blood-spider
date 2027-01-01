"""Check manifest handling, paired input, status, and optional live sample scores."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compare
import peers

LIVE = Path(sys.argv.pop()).resolve() if len(sys.argv) == 2 and not sys.argv[1].startswith("-") else None


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.manifest = self.root / "pages.json"
        self.page = self.root / "private.html"
        self.page.write_text("<p>Original body in the local snapshot</p>", encoding="utf-8")
        self.item = dict(id="one", site="source", kind="article", html=self.page.name,
                         reference="These are the expected words")
        self.manifest.write_text(json.dumps([self.item]), encoding="utf-8")

    def test_one_snapshot_neither_text_nor_path_reported(self):
        received = []

        def spider(binary, html, kind, retry):
            self.assertTrue(retry)
            received.append(html)
            self.page.write_text("Updated on disk", encoding="utf-8")
            return "", "empty"

        def peer(html, kind):
            received.append(html)
            return self.item["reference"], "ok"

        report = compare.measure(self.manifest, Path(sys.executable), True, spider, peer)
        self.assertEqual(len(received), 2)
        self.assertEqual(received[0], received[1])
        self.assertEqual(report["summary"]["article"]["spider"]["empty"], 1)
        for hidden in (received[0], self.item["reference"], self.page.name, str(self.root)):
            self.assertNotIn(hidden, json.dumps(report))

    def test_invalid_manifest(self):
        for data in ([], {}, [dict(self.item, site="")], [dict(self.item, extra=1)],
                     [self.item, self.item], [self.item, dict(self.item, id="two")],
                     [dict(self.item, html="https://example.invalid/")],
                     [dict(self.item, html="../private.html")], [dict(self.item, html="/tmp/data")],
                     [dict(self.item, reference="...")], [dict(self.item, kind="other")],
                     [dict(self.item, html="missing.html")]):
            self.manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                list(compare.pages(self.manifest))
        self.manifest.write_text('[{"id":"a","id":"b"}]', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "repeated field"):
            list(compare.pages(self.manifest))

    def test_large_input(self):
        self.page.write_bytes(b"a" * (4 * 1024**2 - 2))
        self.assertEqual(len(list(compare.pages(self.manifest))), 1)
        self.page.write_bytes(b"a" * (4 * 1024**2 - 1))
        with self.assertRaisesRegex(ValueError, "encoded HTML"):
            list(compare.pages(self.manifest))

    def test_invalid_file(self):
        for raw in (b"", b"\xff", b"q" * (4 * 1024**2 + 1), b"\0" * 710000):
            self.page.write_bytes(raw)
            with self.assertRaises(ValueError):
                list(compare.pages(self.manifest))

    def test_reader_failure_in_report(self):
        stdout = StringIO()
        with (
            patch.object(sys, "argv", ["compare.py", str(self.manifest), "--spider", sys.executable]),
            patch.object(compare, "version", side_effect=compare.PINS.get),
            patch.object(peers, "read_spider", return_value=("", "error")),
            patch.object(peers, "read_trafilatura", return_value=("", "empty")),
            redirect_stdout(stdout),
        ):
            self.assertEqual(compare.main(), 1)
        group = json.loads(stdout.getvalue())["summary"]["article"]
        self.assertEqual(group["spider"]["errors"], 1)
        self.assertEqual(group["trafilatura"]["empty"], 1)
        self.assertEqual(group["paired"]["four"]["ties"], 1)

    def test_no_partial_report(self):
        self.manifest.write_text(json.dumps([self.item, {}]), encoding="utf-8")
        stdout = StringIO()
        with (
            patch.object(sys, "argv", ["compare.py", str(self.manifest), "--spider", sys.executable]),
            patch.object(compare, "version", side_effect=compare.PINS.get),
            patch.object(peers, "read_spider", return_value=("", "empty")),
            patch.object(peers, "read_trafilatura", return_value=("", "empty")),
            redirect_stdout(stdout), redirect_stderr(StringIO()),
            self.assertRaises(SystemExit) as failure,
        ):
            compare.main()
        self.assertEqual(failure.exception.code, 2)
        self.assertEqual(stdout.getvalue(), "")

    @unittest.skipUnless(LIVE, "pass the Spider binary to run both readers")
    def test_live(self):
        stdout = StringIO()
        with patch.object(sys, "argv", ["compare.py", str(HERE / "sample.json"), "--spider", str(LIVE)]), \
                redirect_stdout(stdout):
            self.assertEqual(compare.main(), 0)
        result = json.loads(stdout.getvalue())
        self.assertEqual(result["packages"], compare.PINS)
        self.assertEqual([row["id"] for row in result["rows"]], ["depot", "tickets"])
        for reader in ("spider", "trafilatura"):
            self.assertEqual(result["summary"]["mixed"][reader]["four"], 1.0)
        article = result["summary"]["article"]
        self.assertAlmostEqual(article["spider"]["word"], 1.0)
        self.assertAlmostEqual(article["trafilatura"]["word"], 56 / 58)


if __name__ == "__main__":
    unittest.main()
