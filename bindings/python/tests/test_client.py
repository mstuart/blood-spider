import os
import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from blood_spider import Article, Collection, Page, Spider, SpiderError

STORY = "<h1>News</h1><article><p>The ferry will leave West Pier at 21:30 on Fridays from July.</p></article>"
LINKS = "<a href='a'>α</a>\n<a href='a'>b</a><a>skip</a>"
LARGE = "<a href='x'>a</a>" * 1001


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.spider = Spider()

    def test_selectors(self):
        expected = [Page(True, ["a", "a"]), Page(False, error="limit"), Page(True, [])]
        self.assertEqual(
            self.spider.css_many(iter([LINKS, LARGE, ""]), "a::attr(href)"), expected
        )
        self.assertEqual(
            self.spider.xpath_many([LINKS, LARGE, ""], "//a/@href"), expected
        )
        self.assertEqual(self.spider.css(LINKS, "a"), ["α", "b", "skip"])
        self.assertEqual(self.spider.xpath(LINKS, "//a/@href"), ["a", "a"])
        self.assertEqual(self.spider.css_many([], "a"), [])
        self.assertEqual(
            self.spider.links(LINKS, "https://example.org/news/"),
            ["https://example.org/news/a"],
        )

    def test_archive_links(self):
        html = '<a href="next#top">東京</a>\n<a href="next">again</a><a href="https://a.test/special">A</a>'
        pages = [{"url": url, "html": html} for url in ("https://a.test/docs/", "offline", "https://b.test/news/")]
        pages.append({"url": "https://b.test/", "html": ""})
        self.assertEqual(self.spider.archive_links(iter(pages)), [
            Page(True, ["https://a.test/docs/next", "https://a.test/special"]),
            Page(False, error="invalid_url"),
            Page(True, ["https://b.test/news/next"]),
            Page(True, []),
        ])
        self.assertEqual(self.spider.archive_links([]), [])
        for invalid in (html, {"html": html}, dict(pages[0], id=1), dict(pages[0], html=None)):
            with self.assertRaises(TypeError):
                self.spider.archive_links([invalid])
        with self.assertRaises(TypeError):
            self.spider.links_many(pages, "https://a.test/")
        with self.assertRaisesRegex(ValueError, "4 MiB"):
            self.spider.archive_links([{"url": "https://a.test/", "html": "x" * (4 * 1024**2 - 2)}])

    def test_repaired_selectors(self):
        html = "<li data-id=A data-id=B>Oak"
        large = "<li data-id=x>Hi</li>" * 1001
        expected = [Page(True, []), Page(False, error="limit"), Page(True, ["A"])]
        for select, batch, selector in (
            (self.spider.css, self.spider.css_many, "li::attr(data-id)"),
            (self.spider.xpath, self.spider.xpath_many, "//li/@data-id"),
        ):
            with self.subTest(selector=selector):
                self.assertEqual(select(html, selector), ["B"])
                self.assertEqual(select(html, selector, repair_html=False), ["B"])
                self.assertEqual(select(html, selector, repair_html=True), ["A"])
                self.assertEqual(batch(iter(["", large, html]), selector, repair_html=True), expected)
                with self.assertRaisesRegex(SpiderError, "limit"):
                    select(large, selector, repair_html=True)
                for bad in (" ", "a\0", "--repair-html"):
                    with self.assertRaises(ValueError):
                        batch([], bad, repair_html=True)
                with self.assertRaises(TypeError):
                    select(html, selector, True)
                with self.assertRaises(TypeError):
                    batch([], selector, repair_html=1)

    def test_main_markdown(self):
        nav = "<nav>Home</nav>"
        html = nav + "<main><h1>News</h1></main>"
        deep = "<div>" * 1025
        self.assertEqual(self.spider.markdown(html, main=False), "Home\n\n# News\n")
        self.assertEqual(self.spider.markdown(html, main=True), "# News\n")
        self.assertEqual(self.spider.markdown(nav, main=True), "")
        self.assertEqual(
            self.spider.markdown_many([nav, deep, html], main=True),
            [Page(False, ""), Page(False, error="limit"), Page(True, "# News\n")],
        )
        with self.assertRaisesRegex(SpiderError, "limit"):
            self.spider.markdown(deep, main=True)
        with self.assertRaises(TypeError):
            self.spider.markdown(html, True)
        with self.assertRaises(TypeError):
            self.spider.markdown_many([], main="false")

    def test_collections(self):
        html = "<nav>Home</nav><main><ul><li><a>北</a></li><li>West</li></ul></main>"
        listing = Collection("北\n\nWest", 2, "main")
        self.assertEqual(self.spider.collection(html), listing)
        self.assertEqual(
            self.spider.collection_many(iter(["<nav>Home</nav>", "<div>" * 1025, "<p>East</p>", html])),
            [
                Page(False, Collection("", 0, "document")),
                Page(False, error="limit"),
                Page(True, Collection("East", 1, "document")),
                Page(True, listing),
            ],
        )

    def test_filtered_collections(self):
        html = "<main><div class='filter-options'>Sizes</div><ul><li>North</li><li>North</li></ul></main>"
        full = Collection("Sizes\n\nNorth\n\nNorth", 3, "main")
        kept = Collection("North\n\nNorth", 2, "main")
        self.assertEqual(self.spider.collection(html), full)
        self.assertEqual(self.spider.collection(html, filter_controls=True), kept)
        self.assertEqual(
            self.spider.collection_many(iter(["", html]), filter_controls=True),
            [Page(False, Collection("", 0, "document")), Page(True, kept)],
        )
        self.assertEqual(self.spider.collection_many([html], filter_controls=False), [Page(True, full)])
        with self.assertRaises(TypeError):
            self.spider.collection(html, True)
        for value in (1, "false", None):
            with self.subTest(value=value), self.assertRaises(TypeError):
                self.spider.collection_many([], filter_controls=value)

    @unittest.skipUnless(os.getenv("SPIDER_BAD_BIN"), "requires malformed reply fixture")
    def test_malformed_collections(self):
        bad = Spider(os.environ["SPIDER_BAD_BIN"])
        for case in (
            "overcount", "undercount", "region", "empty-ok",
            "nonempty-failed", "empty-main", "empty-block", "single-lf",
        ):
            with self.subTest(case=case), self.assertRaisesRegex(SpiderError, "invalid collection reply"):
                bad.collection(case)
        with self.assertRaisesRegex(SpiderError, "invalid collection reply"):
            bad.collection("overcount", filter_controls=True)

    def test_readers(self):
        story = self.spider.article(STORY)
        self.assertIsInstance(story, Article)
        self.assertEqual((story.title, story.blocks), ("News", 1))
        self.assertEqual(self.spider.article_many(["", STORY])[1], Page(True, story))
        self.assertEqual(
            self.spider.markdown_many(["", "<h1>News</h1>"]),
            [Page(False, ""), Page(True, "# News\n")],
        )
        self.assertEqual(
            self.spider.markdown("https://example.invalid/"),
            "https://example.invalid/\n",
        )
        text = "hello π " * 20000
        self.assertEqual(
            self.spider.markdown_many([text, text]),
            [Page(True, text.rstrip() + "\n")] * 2,
        )

    def test_extract(self):
        with tempfile.TemporaryDirectory() as tmp:
            schema = Path(tmp) / "typed price.json"
            schema.write_text('{"rows":"div","fields":[{"name":"fare","css":"b","type":"integer"}]}')
            pages = ["<div><b>43</b></div>", "", "<div><b>no</b></div>"]
            good, rejected, review = self.spider.extract_many(pages, schema=schema)
            self.assertEqual(good.unwrap()[0].data, {"fare": 43})
            self.assertEqual(self.spider.extract(pages[0], schema=schema), good.unwrap())
            self.assertEqual(rejected.error, "no_rows")
            self.assertFalse(review.ok)
            self.assertFalse(review.unwrap()[0].ok)
            self.assertEqual(review.unwrap()[0].data, {"fare": None})
            self.assertEqual(review.unwrap()[0].status, {"fare": "invalid"})
        for options in [{}, dict(schema="s", baseline="b"), dict(schema="s", recover_at=75),
                        dict(baseline="b", recover_at=101), dict(baseline="b", recover_at=75.0)]:
            with self.assertRaises(ValueError):
                self.spider.extract("x", **options)

    def test_memory(self):
        examples = Path(__file__).resolve().parents[3] / "examples" / "memory"
        changed = (examples / "changed.html").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            memory = Path(tmp) / "approved layouts.json"
            snapshots = [Path(tmp) / name for name in ("first.json", "second.json")]
            for snapshot in snapshots:
                subprocess.run([
                    self.spider.binary, "record", examples / (snapshot.stem + ".html"),
                    "--schema", examples / snapshot.name, "--output", snapshot,
                ], check=True, timeout=15)
            subprocess.run([
                self.spider.binary, "learn", *snapshots, "--approve", "--output", memory,
            ], check=True, timeout=15)
            saved = memory.read_bytes()
            strict = self.spider.extract(changed, memory=memory)
            self.assertEqual([row.data["price"] for row in strict], [None, 19])
            self.assertEqual(strict[0].status["price"], "candidate")
            self.assertEqual(self.spider.extract(changed, memory=memory, recover_at=89), strict)
            missing, recovered, unknown = self.spider.extract_many(
                ["", changed, changed.replace('"A"', '"C"')], memory=memory, recover_at=88
            )
            self.assertEqual(missing.error, "no_rows")
            self.assertEqual(unknown.error, "invalid_key")
            self.assertTrue(recovered.ok)
            self.assertEqual([row.data["price"] for row in recovered.unwrap()], [14, 19])
            self.assertEqual([row.status["price"] for row in recovered.unwrap()], ["recovered", "ok"])
            lines = self.spider.extract_lines(["", changed], memory=memory, recover_at=88)
            self.assertIn('"price":"recovered"', lines[1])
            with self.spider.extract_session(memory=memory, recover_at=88) as session:
                self.assertEqual(session.extract_lines(["", changed]), lines)
                self.assertEqual(session.extract_many(["", changed]), [missing, recovered])
                self.assertEqual(session.extract(changed), recovered.unwrap())
            baseline = self.spider.extract_many([changed], baseline=snapshots[0], recover_at=88)
            with self.spider.extract_session(baseline=snapshots[0], recover_at=88) as session:
                self.assertEqual(session.extract_many([changed]), baseline)
                self.assertEqual(session.extract_lines([changed]),
                                 self.spider.extract_lines([changed], baseline=snapshots[0], recover_at=88))
            self.assertEqual(memory.read_bytes(), saved)

    def test_invalid_memory_options(self):
        with self.assertRaisesRegex(ValueError, "1000 pages"):
            self.spider.extract_many([""] * 1001, memory="m")
        for options in [
            dict(memory=""), dict(memory="m\0"), dict(memory="m", schema="s"),
            dict(memory="m", baseline="b"), dict(memory="m", schema="s", baseline="b"),
            dict(memory="m", recover_at=74), dict(memory="m", recover_at=101),
            dict(memory="m", recover_at=88.0),
        ]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.spider.extract("x", **options)

    @unittest.skipUnless(os.getenv("SPIDER_BAD_BIN"), "requires malformed reply fixture")
    def test_unrequested_recovery_ends_session(self):
        bad = Spider(os.environ["SPIDER_BAD_BIN"])
        for rule in [{"schema": "s"}, {"baseline": "b"}, {"memory": "--recover-at"}]:
            with self.subTest(rule=rule):
                with self.assertRaisesRegex(SpiderError, "invalid extract reply"):
                    bad.extract("changed", **rule)
                with bad.extract_session(**rule) as session:
                    self.assertEqual(session.extract("old")[0].data, {"fare": 42})
                    with self.assertRaisesRegex(SpiderError, "invalid extract reply"):
                        session.extract("changed")
                    with self.assertRaisesRegex(SpiderError, "closed"):
                        session.extract("old")

    def test_unverified_data_never_published(self):
        frame = b'{"ok":false,"rows":[{"key":"0","ok":false,"data":{"a":42},"status":{"a":"drift"}}]}\\n'
        with patch("blood_spider._execute", return_value=subprocess.CompletedProcess([], 1, frame)):
            with self.assertRaises(SpiderError):
                self.spider.extract("x", schema="s")

    def test_invalid_inputs(self):
        with self.assertRaises(TypeError):
            self.spider.markdown_many("page")
        with self.assertRaises(ValueError):
            self.spider.css("html", "p\0")
        with self.assertRaises(ValueError):
            self.spider.markdown("\n" * 2097152)
        with self.assertRaises(SpiderError) as failed:
            self.spider.css("x" * 1000000, "[")
        self.assertIsNone(failed.exception.page_error)
        with self.assertRaisesRegex(SpiderError, "limit") as rejected:
            self.spider.css(LARGE, "a")
        self.assertEqual(rejected.exception.page_error, "limit")
        with self.assertRaises(SpiderError):
            Spider("/missing/spider").markdown("x")

    def test_bounded_output(self):
        with patch("blood_spider._MAX_OUTPUT", 4096), self.assertRaisesRegex(SpiderError, "output limit"):
            self.spider.markdown_many(["x" * 200000] * 4)

    def test_bad_protocol(self):
        for body in (
            b"",
            b"{}\n",
            b'{"ok":true,"values":[42]}\n',
            b'{"ok":true,"values":[]}',
            b'{"ok":false,"error":"limit"}\n',
        ):
            with (
                patch(
                    "blood_spider._execute",
                    return_value=subprocess.CompletedProcess([], 0, body),
                ),
                self.assertRaises(SpiderError) as failed,
            ):
                self.spider.css("x", "a")
            self.assertIsNone(failed.exception.page_error)

    @unittest.skipUnless(os.getenv("SPIDER_SLOW_BIN"), "requires slow test executable")
    def test_timeout(self):
        with self.assertRaisesRegex(SpiderError, "timed out"):
            Spider(os.environ["SPIDER_SLOW_BIN"], timeout=0.05).article("x")

    @unittest.skipUnless(os.getenv("SPIDER_BAD_BIN"), "requires malformed reply fixture")
    def test_batch_requires_complete_pipes(self):
        bad = os.environ["SPIDER_BAD_BIN"]
        with self.assertRaisesRegex(SpiderError, "timed out"):
            Spider(bad, timeout=0.5).css("held-open", "a")
        with self.assertRaisesRegex(SpiderError, "newline-terminated"):
            Spider(bad).css("newline-flood", "a")
