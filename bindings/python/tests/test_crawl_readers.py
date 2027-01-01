import json
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from blood_spider import (
    Article, ArticleStream, Collection, CollectionStream, CrawlArticle, CrawlCollection, Spider, SpiderError,
)


STORY = """<head><link rel="canonical" href="https://publisher.example/story"></head>
<main><article><h1>Night ferry</h1>
<p>The ferry leaves the east pier at midnight on Fridays.</p>
<p>Early tickets go on sale at the café on Monday.</p></article>
<div class="filter-options">Sizes</div></main>
<nav><a class="next" href="/stall">Next</a></nav>"""


class LiveReaderTest(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.pending = threading.Event()
        self.release = threading.Event()
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                fixture.requests.append(self.path)
                status = 200
                if self.path == "/robots.txt":
                    body = "User-agent: *\nDisallow: /blocked\n"
                elif self.path == "/":
                    body = ('<nav><a class="next" href="/skip">Skip</a><a href="/unused">Other</a>'
                            '<a class="next" href="/blocked">Blocked</a></nav>')
                elif self.path == "/skip":
                    body = '<nav><a class="next" href="/go">Story</a></nav>'
                elif self.path == "/go":
                    body, status = "", 302
                elif self.path == "/story":
                    body = STORY
                elif self.path == "/stall":
                    fixture.pending.set()
                    if not fixture.release.wait(10):
                        return
                    body = STORY
                else:
                    body, status = "", 404
                data = body.encode()
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "/story")
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except ConnectionError:
                    pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{server.server_port}/"
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        self.addCleanup(self.release.set)
        self.spider = Spider(timeout=5)

    def test_skipped_seed_and_child_redirect_to_typed_readers(self):
        story = self.spider.article(STORY)
        self.assertIsInstance(story, Article)
        self.assertEqual(story.canonical, "https://publisher.example/story")
        filtered = self.spider.collection(STORY, filter_controls=True)
        self.assertIsInstance(filtered, Collection)
        self.assertNotIn("Sizes", filtered.text)
        self.assertIn("Sizes", self.spider.collection(STORY).text)
        options = dict(follow="a.next", limit=3, depth=2, jobs=2, window=4, delay_ms=0, retries=0)
        for reader, kind, flags, result in (
            (self.spider.crawl_articles, ArticleStream, {"rolling": True},
             CrawlArticle(self.url + "story", story)),
            (self.spider.crawl_collections, CollectionStream,
             {"rolling_per_worker": True, "filter_controls": True},
             CrawlCollection(self.url + "story", filtered)),
        ):
            self.requests.clear()
            with self.subTest(kind=kind), patch("subprocess.Popen", wraps=subprocess.Popen) as spawn:
                with reader(self.url, **options, **flags) as records:
                    self.assertIsInstance(records, kind)
                    self.assertEqual(list(records), [result])
                    self.assertEqual(list(records), [])
                self.assertEqual(spawn.call_count, 1)
                self.assertEqual(self.requests, ["/robots.txt", "/", "/skip", "/go", "/story"])

    def test_no_matching_text_is_an_exit_error(self):
        for reader in (self.spider.crawl_articles, self.spider.crawl_collections):
            with reader(self.url, depth=0, delay_ms=0) as records:
                with self.assertRaisesRegex(SpiderError, "exited with 1"):
                    next(records)
                self.assertIsNotNone(records._pipes.proc.returncode)

    def test_cancel_in_flight_child_on_early_exit(self):
        with self.spider.crawl_articles(self.url + "story", depth=1, delay_ms=0) as stories:
            self.assertEqual(next(stories).source, self.url + "story")
            self.assertTrue(self.pending.wait(3))
        self.assertIsNotNone(stories._pipes.proc.returncode)
        self.assertFalse(self.release.is_set())
        stories.close()
        self.assertEqual(list(stories), [])


URL = "https://example.test/"
ARTICLE = dict(title="Night ferry", author="", canonical="", published="", text="Departure", blocks=1)
COLLECTION = dict(text="North", region="main", blocks=1)


class ReaderProtocolTest(unittest.TestCase):
    def worker(self, kind, lines, tail="", timeout=5, **options):
        popen = subprocess.Popen
        script = "import sys, time\n"
        for line in lines:
            raw = line if isinstance(line, bytes) else json.dumps(line).encode() + b"\n"
            script += f"sys.stdout.buffer.write({raw!r})\n"
        script += tail

        def spawn(args, **kwargs):
            self.assertEqual(args[1:4], ["crawl", URL, "--stream"])
            self.assertEqual(args[-1], "--" + kind + "s")
            return popen([sys.executable, "-u", "-c", script], **kwargs)

        with patch("blood_spider.subprocess.Popen", side_effect=spawn):
            spider = Spider("stub", timeout=timeout)
            reader = spider.crawl_articles if kind == "article" else spider.crawl_collections
            stream = reader(URL, **options)
        self.addCleanup(stream.close)
        return stream

    def test_invalid_records_cancel_worker(self):
        valid = {"source": URL, "article": ARTICLE}
        cases = [
            b"{broken}\n", b"\xff\n", b'{"source":"a","source":"b"}\n',
            json.dumps(valid).replace('"blocks": 1', '"blocks": 0,"blocks": 1').encode() + b"\n",
            dict(valid, extra=True), {"source": URL, "collection": COLLECTION},
            *(dict(valid, source=url) for url in (
                "https://other.test/", "http://example.test/", URL + "#frag", "https://user@example.test/",
            )),
            *(dict(valid, article=dict(ARTICLE, **changed)) for changed in (
                dict(blocks=True), dict(blocks=2), dict(text="", blocks=0), dict(text="\ud800"),
                dict(author=None), dict(extra=1),
            )),
        ]
        for kind, rows in (("article", cases), ("collection", [
            {"source": URL, "collection": dict(COLLECTION, **changed)}
            for changed in (dict(region="aside"), dict(blocks=3), dict(text="", blocks=0, region="document"))
        ])):
            for row in rows:
                with self.subTest(row=row), self.worker(kind, [row], "time.sleep(15)") as records:
                    with self.assertRaisesRegex(SpiderError, "invalid crawl " + kind):
                        next(records)
                    self.assertIsNotNone(records._pipes.proc.returncode)

    def test_bad_tail_and_deadline_preserve_prefix(self):
        first = {"source": URL + "a", "collection": COLLECTION}
        second = dict(first, source=URL + "b")
        for suffix, tail, options, expected in [
            ([first], "", {}, "invalid crawl collection 2"),
            ([second], "", {"limit": 1}, "invalid crawl collection 2"),
            ([second], "", {"depth": 0}, "invalid crawl collection 2"),
            ([b"{"], "", {}, "unterminated"),
            ([], "sys.exit(2)", {}, "exited with 2"),
            ([], "time.sleep(10)", {"timeout": 0.6}, "timed out"),
        ]:
            with self.subTest(expected=expected), self.worker("collection", [first, *suffix], tail, **options) as rows:
                self.assertEqual(next(rows), CrawlCollection(URL + "a", Collection("North", 1, "main")))
                with self.assertRaisesRegex(SpiderError, expected):
                    next(rows)
                self.assertIsNotNone(rows._pipes.proc.returncode)

    def test_validation_and_https_schedule(self):
        client = Spider("stub", https_pool="pool")
        with patch("blood_spider.subprocess.Popen", side_effect=OSError("stub")) as spawn:
            with self.assertRaises(TypeError):
                client.crawl_articles(URL, filter_controls=True)
            with self.assertRaises(TypeError):
                client.crawl_collections(URL, filter_controls=1)
            for reader in (client.crawl_articles, client.crawl_collections):
                with self.assertRaises(ValueError):
                    reader(URL, rolling=True)
                with self.assertRaises(ValueError):
                    reader("file:///a")
            spawn.assert_not_called()
            with self.assertRaises(SpiderError):
                client.crawl_collections(URL, filter_controls=True, jobs=3, delay_ms=0, retries=0,
                                         window=17, rolling=True)
            self.assertEqual(spawn.call_args.args[0], [
                "stub", "crawl", URL, "--stream", "--depth", "2", "--limit", "50", "--https-pool", "pool",
                "--jobs", "3", "--delay-ms", "0", "--retries", "0", "--window", "17", "--rolling",
                "--collections", "--filter-controls",
            ])
