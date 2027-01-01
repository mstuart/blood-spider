import json
import os
import signal
import subprocess
import sys
import threading
import time
import tracemalloc
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from blood_spider import CrawlPage, CrawlStream, Spider, SpiderError


INDEX = """<a class="product" href="/item#top">Item</a>
<a class="product" href="/item">Duplicate</a>
<a class="product" href="/blocked">Robots</a>
<a class="product" rel="nofollow" href="/private">Private</a>
<a href="/other">Unrelated</a>"""
ITEM = "<h1>Café</h1>\n"


class LiveCrawlTest(unittest.TestCase):
    """Exercise the real CLI against a gated, loopback-only origin."""

    def setUp(self):
        self.requests = []
        self.requested = threading.Event()
        self.release = threading.Event()
        self.status = 200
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
                    body = INDEX
                elif self.path == "/item":
                    fixture.requested.set()
                    if not fixture.release.wait(15):
                        return
                    body, status = ITEM, fixture.status
                elif self.path == "/other":
                    fixture.release.set()
                    body = "Other"
                else:
                    body, status = "", 404
                data = body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except ConnectionError:
                    pass  # The consumer cancelled while this response was gated.

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{server.server_port}/"
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        self.addCleanup(self.release.set)

    def crawl(self):
        return Spider(timeout=8).crawl_pages(self.url, follow="a.product", depth=1, limit=25)

    def test_seed_precedes_gated_child_and_cli_filters_links(self):
        with self.crawl() as pages:
            self.assertIsInstance(pages, CrawlStream)
            self.assertEqual(next(pages), CrawlPage(self.url, INDEX, 200, 0))
            self.assertTrue(self.requested.wait(5))
            self.release.set()
            self.assertEqual(list(pages), [CrawlPage(self.url + "item", ITEM, 200, 1)])
            self.assertEqual(list(pages), [])
        self.assertEqual(self.requests, ["/robots.txt", "/", "/item"])

    def test_seed_only_and_robots_denial(self):
        with Spider(timeout=5).crawl_pages(self.url, depth=0, limit=1) as pages:
            self.assertEqual(list(pages), [CrawlPage(self.url, INDEX, 200, 0)])
        with self.assertRaisesRegex(SpiderError, "Robots"):
            with Spider(timeout=5).crawl_pages(self.url + "blocked") as pages:
                next(pages)
        self.assertEqual(self.requests, ["/robots.txt", "/", "/robots.txt"])

    def test_concurrent_requests_preserve_discovery_order(self):
        # The first child cannot finish until the second request arrives.
        for mode in ({}, {"rolling": True}, {"rolling_per_worker": True}):
            self.release.clear()
            with self.subTest(mode=mode), Spider(timeout=5).crawl_pages(
                self.url, jobs=2, window=4, delay_ms=0, retries=0, **mode,
            ) as pages:
                self.assertEqual(list(pages), [
                    CrawlPage(self.url, INDEX, 200, 0),
                    CrawlPage(self.url + "item", ITEM, 200, 1),
                    CrawlPage(self.url + "other", "Other", 200, 1),
                ])

    def test_late_503_surfaces_after_seed(self):
        self.status = 503
        self.release.set()
        with self.crawl() as pages:
            self.assertEqual(next(pages).url, self.url)
            with self.assertRaisesRegex(SpiderError, "exited with 2.*503"):
                next(pages)
        self.assertIn("/item", self.requests)

    def test_break_reaps_while_response_is_pending(self):
        with self.crawl() as pages:
            for page in pages:
                self.assertEqual(page.depth, 0)
                self.assertTrue(self.requested.wait(5))
                break
        self.assertIsNotNone(pages._pipes.proc.returncode)
        self.assertFalse(self.release.is_set())
        self.assertEqual(list(pages), [])


URL = "https://example.test/"
SEED = {"url": URL, "html": "hello", "status": 200, "depth": 0}
PRELUDE = f"""
import json, sys, time
sys.stdout.reconfigure(encoding="utf-8", newline="\\n")
seed = {SEED!r}
good = json.dumps(seed)
"""


class CrawlProtocolTest(unittest.TestCase):
    def worker(self, body, timeout=4, limit=100):
        popen = subprocess.Popen
        children = []

        def spawn(args, **kwargs):
            self.assertEqual(args, [
                "stub", "crawl", URL, "--stream", "--depth", "1", "--limit", str(limit),
                "--follow", 'a[data-name="a b"]',
            ])
            self.assertFalse(kwargs.get("shell"))
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            child = popen([sys.executable, "-u", "-c", PRELUDE + body], **kwargs)
            children.append(child)
            return child

        with patch("blood_spider.subprocess.Popen", side_effect=spawn):
            pages = Spider("stub", timeout=timeout).crawl_pages(
                URL, follow='a[data-name="a b"]', depth=1, limit=limit,
            )
        self.addCleanup(pages.close)
        child, = children
        return pages, child

    def assert_reaped(self, pages, child):
        self.assertIsNotNone(child.returncode)
        self.assertTrue(child.stdout.closed)
        self.assertTrue(child.stderr.closed)
        pages.close()
        self.assertEqual(list(pages), [])

    def test_invalid_options_never_spawn(self):
        with patch("blood_spider.subprocess.Popen") as popen:
            for url in (
                "", "--renderer", "file:///a", "https://", "https://u:p@host/", "http://host:0/",
                "http://127.1:8000/", "http://127.0.0.01/", "http://0x7f000001/", "http://2130706433/",
                "http://%31%32%37.%31/",
                "http://host:65536/", URL + "\x00", URL + " ", URL + "\\", URL + "a" * 8192,
            ):
                with self.subTest(url=url[:50]), self.assertRaises(ValueError):
                    Spider().crawl_pages(url)
            for key, bad in (
                ("depth", [-1, 33, False, 1.5]), ("limit", [0, 1001, True, 1.5]),
                ("follow", ["", " ", "--renderer", "a\0", "é" * 257, True]),
                ("renderer", ["file"]), ("cookies", ["jar"]),
                ("jobs", [0, 17, False, True, 1.5, "--jobs"]),
                ("delay_ms", [-1, 60001, False, 0.0, "0"]),
                ("retries", [-1, 6, False, 0.0, "0"]),
                ("rolling", [0, 1, None, "true"]), ("rolling_per_worker", [0, 1, None, "true"]),
                ("https_pool", ["spider-pool"]),
            ):
                for value in bad:
                    with self.subTest(key=key, value=value), self.assertRaises((ValueError, TypeError)):
                        Spider().crawl_pages(URL, **{key: value})
            popen.assert_not_called()

    def test_invalid_schedules_never_spawn(self):
        http = "http://example.test/"
        windowed = dict(delay_ms=0, retries=0)
        with patch("blood_spider.subprocess.Popen") as popen:
            for path in ("", " ", "\0pool", "--renderer", " --jobs", URL, True, b"helper"):
                with self.subTest(path=path), self.assertRaises((TypeError, ValueError)):
                    Spider(https_pool=path)
            spider = Spider(https_pool="spider-pool")
            for options in (
                dict(window=2, delay_ms=0), dict(window=2, retries=0),
                dict(window=2, delay_ms=1, retries=0), dict(window=2, delay_ms=0, retries=1),
                dict(rolling=True), dict(rolling_per_worker=True),
                dict(window=2, rolling=True, rolling_per_worker=True, **windowed),
                dict(jobs=4, window=3, **windowed),
                *(dict(window=n, **windowed) for n in (0, 1, 17, True, 4.0, "4")),
            ):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    spider.crawl_pages(http, **options)
            with self.assertRaises(ValueError):
                Spider().crawl_pages(URL, window=2, **windowed)
            for options in (
                dict(window=65), dict(window=1, rolling=True), dict(window=17, rolling_per_worker=True),
            ):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    spider.crawl_pages(URL, **windowed, **options)
            popen.assert_not_called()

    def test_request_timeout_is_separate_from_consumer_deadline(self):
        spider = Spider("stub", timeout=2.5)
        with patch("blood_spider.subprocess.Popen", side_effect=OSError("stub")) as spawn:
            for crawl, flags in (
                (spider.crawl_pages, []),
                (spider.crawl_articles, ["--articles"]),
                (spider.crawl_collections, ["--collections"]),
            ):
                spawn.reset_mock()
                for value in (False, True, 0, -1, 120001, 1.0, "1"):
                    with self.subTest(value=value), self.assertRaisesRegex(ValueError, "request_timeout_ms"):
                        crawl(URL, request_timeout_ms=value)
                spawn.assert_not_called()
                for value in (None, 1, 120000):
                    with self.assertRaisesRegex(SpiderError, "stub"):
                        crawl(URL, request_timeout_ms=value)
                    expected = [] if value is None else ["--timeout-ms", str(value)]
                    self.assertEqual(spawn.call_args.args[0], [
                        "stub", "crawl", URL, "--stream", "--depth", "2", "--limit", "50", *expected, *flags,
                    ])
                    self.assertEqual(spider.timeout, 2.5)

    def test_schedule_arguments_and_helper_scope(self):
        helper = Path("trusted folder") / "spider-pool"
        spider = Spider("stub", https_pool=helper)
        http = "http://example.test/"
        pool = ["--https-pool", str(helper)]
        zeros = ["--delay-ms", "0", "--retries", "0"]

        def check(url, expected, **options):
            with patch("blood_spider.subprocess.Popen", side_effect=OSError("stub")) as popen:
                with self.assertRaisesRegex(SpiderError, "stub"):
                    spider.crawl_pages(url, **options)
            self.assertEqual(popen.call_args.args[0], [
                "stub", "crawl", url, "--stream", "--depth", "2", "--limit", "50", *expected,
            ])

        check(http, [])
        check(URL.upper(), pool)
        check(http, ["--jobs", "16", "--delay-ms", "60000", "--retries", "5"],
              jobs=16, delay_ms=60000, retries=5)
        check(http, ["--jobs", "1", *zeros, "--window", "1", "--rolling-per-worker"],
              jobs=1, delay_ms=0, retries=0, window=1, rolling_per_worker=True)
        check(http, [*zeros, "--window", "16", "--rolling"],
              delay_ms=0, retries=0, window=16, rolling=True)
        check(URL, [*pool, *zeros, "--window", "2"], delay_ms=0, retries=0, window=2)
        for size in (2, 4, 16, 17, 64):
            check(URL, [*pool, *zeros, "--window", str(size), "--rolling"],
                  delay_ms=0, retries=0, window=size, rolling=True)

    def test_empty_or_bad_seed(self):
        bad = [
            b"", b"\n", b"\xff\n", b"{broken}\n", b"{}\n", b"[]\n",
            json.dumps(SEED).replace("{", '{"depth":0,').encode() + b"\n",
        ]
        for fields in (
            dict(html=None), dict(html="\ud800"), dict(status=True), dict(status=206),
            dict(status=500), dict(depth=0.0), dict(depth=False), dict(depth=1), dict(extra=True),
            dict(url="https://other.test/"), dict(url=URL + "#fragment"), dict(url="file:///a"),
        ):
            bad.append(json.dumps({**SEED, **fields}).encode() + b"\n")
        for raw in bad:
            with self.subTest(raw=raw):
                pages, child = self.worker(f"sys.stdout.buffer.write({raw!r})")
                with self.assertRaises(SpiderError):
                    next(pages)
                self.assert_reaped(pages, child)

    def test_prefix_survives_bad_tail_and_terminal_errors(self):
        for tail, message in (
            ("sys.exit(1)", "exited with 1"),
            ("print('failed', file=sys.stderr); sys.exit(2)", "exited with 2.*failed"),
            ("sys.stdout.write(good)", "unterminated"),
            ("print('broken')", "invalid crawl page 2"),
            ("print(json.dumps(dict(seed, depth=1)))", "invalid crawl page 2"),
            ("print(json.dumps(dict(seed, url=seed['url']+'b', depth=2)))", "invalid crawl page 2"),
        ):
            with self.subTest(tail=tail):
                pages, child = self.worker("print(good); " + tail)
                self.assertEqual(next(pages), CrawlPage(URL, "hello", 200, 0))
                with self.assertRaisesRegex(SpiderError, message):
                    next(pages)
                self.assert_reaped(pages, child)

    def test_budget_and_size_limits(self):
        for body, message in (
            ("print(good); print(json.dumps(dict(seed, url=seed['url']+'b', depth=1)))", "page 2"),
            ("print(json.dumps(dict(seed, html='é' * 1048577), ensure_ascii=False))", "page 1"),
            ("sys.stdout.write('x' * (13 * 1024**2)); time.sleep(30)", "size limit"),
            ("sys.stderr.write('x' * (2 * 1024**2)); time.sleep(30)", "stderr"),
        ):
            with self.subTest(message=message):
                pages, child = self.worker(body, limit=1)
                with self.assertRaisesRegex(SpiderError, message):
                    list(pages)
                self.assert_reaped(pages, child)

    def test_close_interrupts_pending_next_and_reaps(self):
        for body, phase in (
            ("sys.stdout.write('x')", "read_page"),
            ("import os; os.close(1)", "finish"),
            ("import os; os.close(1); os.close(2)", "wait"),
        ):
            with self.subTest(body=body), ThreadPoolExecutor(2) as pool:
                pages, child = self.worker(body + "; time.sleep(20)", timeout=6)
                entered = threading.Event()
                target = child if phase == "wait" else pages._pipes
                wait = getattr(target, phase)

                def marked_wait(*args, **kwargs):
                    entered.set()
                    return wait(*args, **kwargs)

                with patch.object(target, phase, side_effect=marked_wait):
                    pending = pool.submit(next, pages)
                    self.assertTrue(entered.wait(2))
                    with self.assertRaisesRegex(SpiderError, "busy"):
                        next(pages)
                    pool.submit(pages.close).result(timeout=2)
                    with self.assertRaises(StopIteration):
                        pending.result(timeout=2)
                self.assert_reaped(pages, child)

    def test_deadline_covers_incomplete_line_and_exit(self):
        for body in ("sys.stdout.write('x')", "import os; os.close(1)"):
            with self.subTest(body=body):
                pages, child = self.worker(body + "; time.sleep(30)", timeout=0.4)
                with self.assertRaisesRegex(SpiderError, "timed out"):
                    next(pages)
                self.assert_reaped(pages, child)

    @unittest.skipUnless(os.name == "posix", "requires POSIX process groups")
    def test_timeout_cancels_group_when_only_stderr_is_open(self):
        # Hold a second copy of the write end like a helper that outlived the CLI.
        read_fd, write_fd = os.pipe()
        with os.fdopen(read_fd, "rb", buffering=0) as reader, os.fdopen(write_fd, "wb") as writer:
            with subprocess.Popen(
                [sys.executable, "-c", PRELUDE + "print(good)"], stdout=subprocess.PIPE,
                stderr=writer, start_new_session=True, bufsize=0,
            ) as child:
                child.stderr = reader
                with patch("blood_spider.subprocess.Popen", return_value=child):
                    pages = Spider("stub", timeout=0.4).crawl_pages(URL)
                with pages, patch("os.killpg", wraps=os.killpg) as cancel:
                    self.assertEqual(next(pages).url, URL)
                    with self.assertRaisesRegex(SpiderError, "timed out"):
                        next(pages)
                    cancel.assert_called_once_with(child.pid, signal.SIGKILL)
                    self.assert_reaped(pages, child)

    def test_idle_time_and_consumer_exception(self):
        pages, child = self.worker("print(good); time.sleep(30)", timeout=1)
        with self.assertRaisesRegex(ValueError, "consumer"):
            with pages:
                time.sleep(1.1)
                self.assertEqual(next(pages).url, URL)
                raise ValueError("consumer")
        self.assert_reaped(pages, child)

    def test_backpressure_and_total_output_over_64_mib(self):
        pages, child = self.worker("""
print(good)
html = 'x' * 1024**2
for i in range(65):
    print(json.dumps(dict(seed, html=html, url=seed['url'] + str(i), depth=1)))
""")
        self.assertEqual(next(pages).url, URL)
        # The pipe must fill and block the child while the iterator is idle.
        with self.assertRaises(subprocess.TimeoutExpired):
            child.wait(timeout=0.25)
        measure = not tracemalloc.is_tracing()
        if measure:
            tracemalloc.start()
            self.addCleanup(tracemalloc.stop)
        self.assertEqual(sum(len(page.html) for page in pages), 65 * 1024**2)
        if measure:
            self.assertLess(tracemalloc.get_traced_memory()[1], 24 * 1024**2)
        self.assert_reaped(pages, child)
