import json
import subprocess
import unittest
from unittest.mock import patch

from blood_spider import Page, ProseSession, Spider, SpiderError


STORY = (
    "<article><h1>Crossing times</h1><div itemprop='articleBody'>"
    "<p>The ferry leaves the <strong>east pier</strong> every half hour.</p>"
    "<h2>Last crossing</h2><p>Check the timetable before you leave.</p></div></article>"
)
BODY = "The ferry leaves the east pier every half hour.\nLast crossing\nCheck the timetable before you leave."
MARKDOWN = "The ferry leaves the **east pier** every half hour.\n\n## Last crossing\n\nCheck the timetable before you leave.\n"
LARGE = "<!--" + "x" * (2 * 1024**2) + "-->" + STORY


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.spider = Spider()

    def test_reject_inconsistent_articles_and_ambiguous_prose(self):
        article = dict(title="", author="", published="", canonical="", text="A sample line", blocks=1)
        for fields in (
            dict(blocks=2), dict(text="first\n\nsecond"), dict(text="a\nb"), dict(text="a\rb"),
            dict(text="a\n\n \t", blocks=2), dict(blocks=True), dict(author="\ud800"), dict(extra=1),
        ):
            frame = json.dumps(dict(ok=True, article={**article, **fields})).encode() + b"\n"
            proc = subprocess.CompletedProcess([], 0, frame)
            with self.subTest(fields=fields), patch("blood_spider._execute", return_value=proc):
                with self.assertRaisesRegex(SpiderError, "invalid article reply"):
                    self.spider.article("x")
        frame = b'{"ok":true,"text":"first","markdown":"another"}\n'
        proc = subprocess.CompletedProcess([], 0, frame)
        for markdown in (True, False):
            with patch("blood_spider._execute", return_value=proc):
                with self.assertRaisesRegex(SpiderError, "invalid prose reply"):
                    self.spider.prose("x", markdown=markdown)
            with self.spider.prose_session(markdown=markdown) as session:
                with patch.object(session._pipes, "exchange", return_value=frame):
                    with self.assertRaisesRegex(SpiderError, "invalid prose reply"):
                        session.prose("x")
                with self.assertRaisesRegex(SpiderError, "closed"):
                    session.prose("x")

    def test_prose_keeps_empty_and_rejected_results_distinct(self):
        self.assertEqual(self.spider.prose(STORY), BODY)
        self.assertEqual(self.spider.prose(STORY, markdown=True), MARKDOWN)
        self.assertEqual(self.spider.prose_many([LARGE, "", STORY]), [
            Page(False, error="limit"), Page(False, ""), Page(True, BODY),
        ])
        with self.assertRaises(SpiderError):
            self.spider.prose(LARGE)

    def test_worker_reuse_and_pinned_format(self):
        with patch("subprocess.Popen", wraps=subprocess.Popen) as spawn:
            with self.spider.prose_session(markdown=True) as session:
                self.assertIsInstance(session, ProseSession)
                self.assertEqual(session.prose_many([]), [])
                self.assertEqual(session.prose_many(iter(["", LARGE])), [
                    Page(False, ""), Page(False, error="limit"),
                ])
                self.assertEqual(session.prose(STORY), MARKDOWN)
                with self.assertRaises(TypeError):
                    session.prose_many([STORY, None])
                self.assertEqual(session.prose(STORY), MARKDOWN)
            self.assertEqual(spawn.call_count, 1)
            self.assertEqual(spawn.call_args.args[0][1:], ["batch", "prose", "--markdown"])
        with self.assertRaises(SpiderError):
            session.prose(STORY)

    def test_large_page_options(self):
        self.assertEqual(self.spider.prose(LARGE, large_file=True), BODY)
        self.assertEqual(self.spider.article(LARGE, large_file=True), self.spider.article(STORY))
        self.assertEqual(
            self.spider.collection(LARGE, filter_controls=True, large_file=True),
            self.spider.collection(STORY, filter_controls=True),
        )
        main = self.spider.markdown(STORY, main=True)
        self.assertEqual(self.spider.markdown(LARGE, main=True, large_file=True), main)
        with self.spider.markdown_session(main=True, large_file=True) as session:
            self.assertEqual(session.markdown(LARGE), main)
        with self.spider.prose_session(markdown=True, large_file=True) as session:
            self.assertEqual(session.prose(LARGE), MARKDOWN)
            with self.assertRaisesRegex(ValueError, "4 MiB"):
                session.prose('"' * (2 * 1024**2))
            self.assertEqual(session.prose(STORY), MARKDOWN)

    def test_flags_must_be_boolean(self):
        with patch("subprocess.Popen") as spawn:
            for reader in (self.spider.article_many, self.spider.collection_many,
                           self.spider.prose_many, self.spider.markdown_many):
                with self.assertRaisesRegex(TypeError, "large_file"):
                    reader([], large_file="false")
            with self.assertRaisesRegex(TypeError, "markdown"):
                self.spider.prose_session(markdown=1)
            with self.assertRaisesRegex(TypeError, "large_file"):
                self.spider.markdown_session(large_file=1)
            spawn.assert_not_called()
