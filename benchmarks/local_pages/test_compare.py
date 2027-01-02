"""Check manifest handling, paired input, status, and optional live sample scores."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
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

    def test_changed_executable_discards_report(self):
        binary = self.root / "reader"
        binary.write_bytes(b"first build")

        def peer(html, kind):
            binary.write_bytes(b"second build")
            return "", "empty"

        with self.assertRaisesRegex(ValueError, "executable changed"):
            compare.measure(self.manifest, binary, False, lambda *args: ("", "empty"), peer)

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

    def test_symlink_loop_is_input_error(self):
        loop = self.root / "private-loop.html"
        loop.symlink_to(loop.name)
        self.manifest.write_text(json.dumps([dict(self.item, html=loop.name)]), encoding="utf-8")
        for manifest, binary in ((self.manifest, sys.executable), (loop, sys.executable), (self.manifest, loop)):
            stdout, stderr = StringIO(), StringIO()
            with (
                self.subTest(manifest=manifest, binary=binary),
                patch.object(sys, "argv", ["compare.py", str(manifest), "--spider", str(binary)]),
                patch.object(compare, "version", side_effect=compare.PINS.get),
                redirect_stdout(stdout), redirect_stderr(stderr),
            ):
                with self.assertRaises(SystemExit) as failure:
                    compare.main()
                self.assertEqual(failure.exception.code, 2)
                self.assertEqual(stdout.getvalue(), "")
                self.assertNotIn(loop.name, stderr.getvalue())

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

    @patch("peers.Spider")
    def test_shutdown_discards_output(self, client):
        stdout, stderr = StringIO(), StringIO()
        worker = client.return_value.article_session.return_value
        worker.article.return_value.text = "recovered"
        worker.close.side_effect = peers.SpiderError("unexpected final exit")
        with (
            patch.object(sys, "argv", ["compare.py", str(self.manifest), "--spider", sys.executable, "--persistent"]),
            patch.object(compare, "version", side_effect=compare.PINS.get),
            patch.object(peers, "read_trafilatura", return_value=("", "empty")),
            redirect_stdout(stdout), redirect_stderr(stderr), self.assertRaises(SystemExit) as failure,
        ):
            compare.main()
        self.assertEqual(failure.exception.code, 2)
        self.assertIn("shutdown", stderr.getvalue())
        self.assertEqual(stdout.getvalue(), "")

    @unittest.skipUnless(LIVE, "pass the Spider binary to compare recovery modes")
    def test_live_retry_diff(self):
        import diff

        paths = []
        for retry in (False, True):
            argv = ["compare.py", str(HERE / "retry.json"), "--persistent", "--spider", str(LIVE)]
            if retry:
                argv.append("--resolve-streams")
            stdout = StringIO()
            with patch.object(sys, "argv", argv), redirect_stdout(stdout):
                self.assertEqual(compare.main(), 0)
            target = self.root / f"run-{retry}.json"
            target.write_text(stdout.getvalue(), encoding="utf-8")
            paths.append(str(target))
        stdout = StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(diff.main(paths), 0)
        result = json.loads(stdout.getvalue())
        change, = result["changed"]
        self.assertEqual(change["id"], "stops")
        self.assertEqual(change["before"]["status"], "empty")
        self.assertEqual(change["after"], dict(status="ok", word=1.0, four=1.0))
        self.assertEqual(result["summary"]["article"]["delta"]["empty"], -1)

    @unittest.skipUnless(LIVE, "pass the Spider binary to run both readers")
    def test_editorial(self):
        import diff

        folder = HERE / "editorial"
        release, labels = (diff.load(folder / name) for name in ("release.json", "labels.json"))
        self.assertEqual(release["spider_sha256"], "7c93d5d1265981f6bae3432dda66d6689438f5e1a714ede3c1a781cfb41e66e9")
        self.assertEqual(labels["spider_sha256"], "1b7eea66da794ee1acdc0547d29ccb5e9b50076337c9010d5656d5eedec47e9a")
        self.assertEqual(diff.diff(release, labels)["changed"], [])
        self.assertEqual({k: g["pages"] for k, g in labels["summary"].items()}, {"article": 6, "mixed": 6})
        terms = diff.load(folder / "terms.json")
        self.assertEqual(terms["spider_sha256"], "4586be31bd203156c3b94c910e2d299634da6ac94446cc02fc89ac81555c9abf")
        change, = diff.diff(labels, terms)["changed"]
        self.assertEqual(change["id"], "m-satchel")
        for metric in ("word", "four"):
            self.assertGreater(change["after"][metric], change["before"][metric])
        self.assertEqual(change["after"], terms["rows"]["m-satchel"]["trafilatura"])
        supplements = diff.load(folder / "supplements.json")
        self.assertEqual(supplements["spider_sha256"], "855cc7bbad84a5c004a0dd24360eb36c4871622160769a48aef79ad33f3b975a")
        change, = diff.diff(terms, supplements)["changed"]
        self.assertEqual(change["id"], "a-folding-chairs")
        self.assertEqual(change["after"], dict(word=1.0, four=1.0, status="ok"))
        self.check_local_rows(folder, supplements)

    def check_local_rows(self, folder, expected):
        actual = compare.measure(folder / "manifest.json", LIVE, False, peers.read_spider, peers.read_trafilatura)
        self.assertEqual(actual["summary"], expected["summary"])
        self.assertEqual({row["id"]: row for row in actual["rows"]}, expected["rows"])

    @unittest.skipUnless(LIVE, "pass the Spider binary to run both readers")
    def test_first_read(self):
        import diff

        folder = HERE / "first_read"
        release, first, revised = (diff.load(folder / name) for name in ("release.json", "first.json", "revised.json"))
        self.assertEqual(release["spider_sha256"], "7c93d5d1265981f6bae3432dda66d6689438f5e1a714ede3c1a781cfb41e66e9")
        self.assertEqual(first["spider_sha256"], "ad9ed82826e4566538c796409a5062c025761828159ec3830a1538fed3d161f0")
        self.assertEqual(revised["spider_sha256"], "3ed8dd1b168208bb8ce1854a74fdf0e10047199289305542ab10def57353b1dd")
        self.assertEqual(len(first["rows"]), 8)
        changed, = diff.diff(release, first)["changed"]
        self.assertEqual(changed["id"], "place-class")
        changes = diff.diff(first, revised)["changed"]
        self.assertEqual({row["id"] for row in changes}, {"story-01", "place-class"})
        for row in changes:
            for key in ("word", "four"):
                self.assertGreater(row["after"][key], row["before"][key])
        self.check_local_rows(folder, revised)

    @unittest.skipUnless(LIVE, "pass the Spider binary to run both readers")
    def test_layouts(self):
        import diff

        folder = HERE / "layouts"
        before, after = (diff.load(folder / name) for name in ("before.json", "after.json"))
        self.assertEqual(before["spider_sha256"], "168886620471009176a9afae28293b9becbed40940d7d2b0569f92005a13323a")
        self.assertEqual(after["spider_sha256"], "ad9ed82826e4566538c796409a5062c025761828159ec3830a1538fed3d161f0")
        changed = diff.diff(before, after)["changed"]
        self.assertEqual({c["id"] for c in changed}, {"villages-mixed-links", "lamp-grouped"})
        for row in changed:
            self.assertEqual(row["after"], {"status": "ok", "word": 1.0, "four": 1.0})
            for metric in ("word", "four"):
                self.assertLess(row["before"][metric], row["after"][metric])
        self.check_local_rows(folder, after)

    @unittest.skipUnless(LIVE, "pass the Spider binary to run both readers")
    def test_field_notes(self):
        import diff

        folder = HERE / "field_notes"
        release = diff.load(folder / "release.json")
        first = diff.load(folder / "first.json")
        self.assertEqual(release["spider_sha256"], "7c93d5d1265981f6bae3432dda66d6689438f5e1a714ede3c1a781cfb41e66e9")
        self.assertEqual(first["spider_sha256"], "855cc7bbad84a5c004a0dd24360eb36c4871622160769a48aef79ad33f3b975a")
        self.assertEqual(diff.diff(release, first)["changed"], [])
        self.assertEqual(len(first["rows"]), 12)
        revised = diff.load(folder / "revised.json")
        self.assertEqual(revised["spider_sha256"], "a989485183382dcf6327206ee5906d87dd64ccec125225f98150d05cea153343")
        changes = diff.diff(first, revised)["changed"]
        self.assertEqual({c["id"] for c in changes}, {"help-around-town", "indexer", "potting-tray"})
        for change in changes:
            self.assertEqual(change["after"], revised["rows"][change["id"]]["trafilatura"])
            for metric in ("word", "four"):
                self.assertGreater(change["after"][metric], change["before"][metric])
        self.check_local_rows(folder, revised)

    @unittest.skipUnless(LIVE, "pass the Spider binary to run the agent example")
    def test_product_button(self):
        page = HERE / "field_notes" / "potting-tray.html"
        result = subprocess.run(
            [LIVE, "extract", page, "--css", "main .buy button", "--values"],
            check=True, capture_output=True, timeout=10,
        )
        self.assertEqual(json.loads(result.stdout), ["Add to bag"])

    @unittest.skipUnless(LIVE, "pass the Spider binary to run both readers")
    def test_live(self):
        def run(*flags):
            stdout = StringIO()
            argv = ["compare.py", str(HERE / "sample.json"), "--spider", str(LIVE), *flags]
            with patch.object(sys, "argv", argv), redirect_stdout(stdout):
                self.assertEqual(compare.main(), 0)
            return stdout.getvalue()

        ordinary = run()
        self.assertEqual(run("--persistent"), ordinary)
        self.assertEqual(run("--persistent", "--resolve-streams"), run("--resolve-streams"))
        result = json.loads(ordinary)
        self.assertEqual(result["packages"], compare.PINS)
        self.assertEqual([row["id"] for row in result["rows"]], ["depot", "tickets"])
        for reader in ("spider", "trafilatura"):
            self.assertEqual(result["summary"]["mixed"][reader]["four"], 1.0)
        article = result["summary"]["article"]
        self.assertAlmostEqual(article["spider"]["word"], 1.0)
        self.assertAlmostEqual(article["trafilatura"]["word"], 56 / 58)


if __name__ == "__main__":
    unittest.main()
