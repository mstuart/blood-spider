import os
import subprocess
import unittest
from unittest.mock import patch

from blood_spider import Article, Page, Spider, SpiderError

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

    def test_invalid_inputs(self):
        with self.assertRaises(TypeError):
            self.spider.markdown_many("page")
        with self.assertRaises(ValueError):
            self.spider.css("html", "p\0")
        with self.assertRaises(ValueError):
            self.spider.markdown("\n" * 2097152)
        with self.assertRaises(SpiderError):
            self.spider.css("x" * 1000000, "[")
        with self.assertRaisesRegex(SpiderError, "limit"):
            self.spider.css(LARGE, "a")
        with self.assertRaises(SpiderError):
            Spider("/missing/spider").markdown("x")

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
                    "subprocess.run",
                    return_value=subprocess.CompletedProcess([], 0, body),
                ),
                self.assertRaises(SpiderError),
            ):
                self.spider.css("x", "a")

    @unittest.skipUnless(os.getenv("SPIDER_SLOW_BIN"), "requires slow test executable")
    def test_timeout(self):
        with self.assertRaisesRegex(SpiderError, "timed out"):
            Spider(os.environ["SPIDER_SLOW_BIN"], timeout=0.05).article("x")
