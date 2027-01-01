import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from blood_spider import Page, Spider, SpiderError


HTML = "<div><b>43</b></div>"
SCHEMA = '{"rows":"div","fields":[{"name":"fare","css":"b","type":"integer"}]}'


class SessionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.schema = Path(directory.name) / "typed fare.json"
        self.schema.write_text(SCHEMA, encoding="utf-8")
        self.spider = Spider(timeout=5)

    def test_markdown_session_pins_mode_and_retains_empty_output(self):
        nav = "<nav>Menu</nav>"
        html = nav + "<main><h2>Café</h2></main>"
        deep = "<div>" * 1025
        with patch("subprocess.Popen", wraps=subprocess.Popen) as spawn:
            with self.assertRaises(TypeError):
                self.spider.markdown_session(main="false")
            with self.spider.markdown_session(main=True) as session:
                self.assertEqual(session.markdown_many([]), [])
                with self.assertRaises(TypeError):
                    session.markdown_many([html, None])
                self.assertEqual(session.markdown(nav), "")
                with self.assertRaisesRegex(SpiderError, "limit"):
                    session.markdown(deep)
                self.assertEqual(
                    session.markdown_many(iter([nav, deep, html])),
                    [Page(False, ""), Page(False, error="limit"), Page(True, "## Café\n")],
                )
                self.assertEqual(session.markdown(html), "## Café\n")
            spawn.assert_called_once()
            self.assertEqual(spawn.call_args.args[0][1:], ["batch", "markdown", "--main"])
        with self.assertRaisesRegex(SpiderError, "closed"):
            session.markdown(html)
        with self.spider.markdown_session() as full:
            self.assertEqual(full.markdown(html), "Menu\n\n## Café\n")

    def test_markdown_focus_validates_flags_before_starting_a_worker(self):
        with patch("subprocess.Popen") as spawn:
            for method, args in (
                (self.spider.markdown_session, ()),
                (self.spider.markdown_many, ([],)),
                (self.spider.markdown, ("<main>News</main>",)),
            ):
                with self.subTest(method=method.__name__):
                    with self.assertRaisesRegex(TypeError, "focus"):
                        method(*args, focus=1)
                    with self.assertRaisesRegex(ValueError, "mutually exclusive"):
                        method(*args, main=True, focus=True)
            spawn.assert_not_called()

    def test_markdown_focus_pins_mode_across_pages(self):
        html = "<nav>Index</nav><main><h1>Crossings</h1><p>Evening ferries leave from the north pier.</p></main>"
        expected = self.spider.markdown(html, focus=True)
        self.assertIn("Evening ferries", expected)
        pages = [html, "", html]
        batch = self.spider.markdown_many(pages, focus=True)
        self.assertEqual(batch, [Page(True, expected), Page(False, ""), Page(True, expected)])
        with patch("subprocess.Popen", wraps=subprocess.Popen) as spawn:
            with self.spider.markdown_session(focus=True, large_file=True) as session:
                self.assertEqual(session.markdown_many(pages), batch)
                self.assertEqual(session.markdown(html), expected)
            spawn.assert_called_once()
            self.assertEqual(
                spawn.call_args.args[0][1:], ["batch", "markdown", "--focus", "--large-file"]
            )

    def test_archive_session_uses_one_worker_and_a_new_base_per_page(self):
        html = '<a href="next#top">東京</a><a href="https://a.test/more">More</a>'
        pages = [{"url": url, "html": html} for url in ("https://a.test/docs/", "offline", "https://b.test/")]
        expected = self.spider.archive_links(pages)
        with patch("subprocess.Popen", wraps=subprocess.Popen) as spawn:
            with self.spider.archive_session() as session:
                self.assertEqual(session.archive_links([]), [])
                self.assertEqual(session.links(html, pages[0]["url"]), expected[0].unwrap())
                with self.assertRaises(TypeError):
                    session.archive_links([pages[0], {"html": html}])
                with self.assertRaisesRegex(SpiderError, "invalid_url") as rejected:
                    session.links(html, "offline")
                self.assertEqual(rejected.exception.page_error, expected[1].error)
                self.assertEqual(session.archive_links(iter(pages)), expected)
                self.assertEqual(session.links(html, "https://b.test/"), ["https://b.test/next"])
            spawn.assert_called_once()
            self.assertEqual(spawn.call_args.args[0][1:], ["batch", "links"])
        with self.assertRaisesRegex(SpiderError, "closed"):
            session.archive_links([])

    def test_keeps_loaded_schema_and_accumulates_failures(self):
        pages = [HTML, "", "<div><b>no</b></div>", "<div><b>56</b></div>"]
        expected = self.spider.extract_many(pages, schema=self.schema)
        with self.spider.extract_session(schema=self.schema) as session:
            self.assertEqual(session.extract(pages[0]), expected[0].unwrap())
            self.schema.write_text(SCHEMA.replace("fare", "other"), encoding="utf-8")
            self.assertEqual(session.extract_many([pages[1]]), [Page(False, error="no_rows")])
            with self.assertRaisesRegex(SpiderError, "no_rows"):
                session.extract("")
            self.assertEqual(session.extract_many(iter(pages)), expected)
            self.assertEqual(session.extract_many([]), [])
            self.assertEqual(session.extract(pages[-1]), expected[-1].unwrap())
        session.close()
        with self.assertRaisesRegex(SpiderError, "closed"):
            session.extract_many([])
        self.assertEqual(self.spider.extract(HTML, schema=self.schema)[0].data, {"other": 43})

    def test_invalid_options_and_startup(self):
        for options in (
            {}, dict(schema="s", baseline="b"), dict(memory=""), dict(baseline="b\0"),
            dict(schema="s", recover_at=75), dict(baseline="b", recover_at=True),
            dict(memory="m", recover_at=101),
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.spider.extract_session(**options)
        with self.assertRaisesRegex(SpiderError, "cannot run Spider"):
            Spider(self.schema.parent / "absent").extract_session(schema=self.schema)
        for send in (True, False):
            with self.subTest(send=send), self.assertRaises(SpiderError):
                with self.spider.extract_session(schema=self.schema.parent / "missing") as session:
                    if send:
                        session.extract(HTML)

    def test_oversized_pages_rejected_before_encoding(self):
        oversized = "x" * (4 * 1024**2 - 1)
        half = "x" * (2 * 1024**2)
        with self.spider.extract_session(schema=self.schema) as session:
            with patch("blood_spider.json.dumps", side_effect=AssertionError("encoded oversized page")):
                with self.assertRaisesRegex(ValueError, "page 1 exceeds 4 MiB"):
                    session.extract(oversized)
                with self.assertRaisesRegex(ValueError, "page 1 exceeds 4 MiB"):
                    self.spider.archive_links([{"url": half, "html": half}])
            with self.assertRaisesRegex(ValueError, "1000 pages"):
                session.extract_many([""] * 1000 + [oversized])
            with self.assertRaisesRegex(ValueError, "page 1 exceeds 4 MiB"):
                session.extract("é" * (2 * 1024**2))
            self.assertEqual(session.extract(HTML)[0].data, {"fare": 43})

    def test_invalid_batch_sends_nothing(self):
        with self.spider.extract_session(schema=self.schema) as session:
            with self.assertRaises(TypeError):
                session.extract_many(HTML)
            with self.assertRaises(TypeError):
                session.extract_many([HTML, None])
            with self.assertRaisesRegex(ValueError, "1000 pages"):
                session.extract_many([""] * 1001)
            with self.assertRaisesRegex(ValueError, "4 MiB"):
                session.extract("\n" * 2097152)
            with self.assertRaisesRegex(ValueError, "16 MiB"):
                session.extract_many(["a" * (1024**2)] * 16)
            self.assertEqual(session.extract(HTML)[0].data, {"fare": 43})

    def test_concurrent_calls_rejected(self):
        entered, release = threading.Event(), threading.Event()

        def blocked():
            entered.set()
            self.assertTrue(release.wait(5))
            yield HTML

        with self.spider.extract_session(schema=self.schema) as session, ThreadPoolExecutor(1) as pool:
            result = pool.submit(session.extract_many, blocked())
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaisesRegex(SpiderError, "busy"):
                    session.extract(HTML)
                with self.assertRaisesRegex(SpiderError, "busy"):
                    session.close()
            finally:
                release.set()
            self.assertTrue(result.result(timeout=5)[0].ok)
            with self.assertRaisesRegex(SpiderError, "already entered"):
                with session:
                    pass

    @unittest.skipUnless(hasattr(os, "register_at_fork"), "requires POSIX fork")
    def test_forked_child_releases_pipes_without_stopping_parent_worker(self):
        with self.spider.extract_session(schema=self.schema) as session:
            expected = session.extract(HTML)
            parent, child = socket.socketpair()
            with parent, child, warnings.catch_warnings():
                # Python 3.12 warns about forking a multithreaded process.
                warnings.filterwarnings("ignore", ".*multi-threaded.*fork", DeprecationWarning)
                parent.settimeout(10)
                child.settimeout(10)
                pid = os.fork()
                if pid == 0:
                    try:
                        parent.close()
                        with self.assertRaisesRegex(SpiderError, "another process"):
                            session.extract_many([])
                        session.close()
                        child.sendall(b"R")
                        # Stay alive until the parent has verified shutdown.
                        if child.recv(1) == b"C":
                            os._exit(0)
                    finally:
                        os._exit(1)
                child.close()
                try:
                    self.assertEqual(parent.recv(1), b"R")
                    self.assertEqual(session.extract(HTML), expected)
                    session.close()
                    parent.sendall(b"C")
                finally:
                    parent.close()
                    _, status = os.waitpid(pid, 0)
                self.assertEqual(status, 0)


# Run real pipes with a portable test child, including on systems without shebang support.
PRELUDE = """
import sys, time
sys.stdout.reconfigure(encoding='utf-8', newline='\\n')
good = '{"ok":true,"rows":[{"key":"0","ok":true,"data":{"x":42},"status":{"x":"ok"}}]}'
failed = '{"ok":false,"error":"no_rows"}'
"""


class ProtocolTest(unittest.TestCase):
    def worker(self, body, timeout=4):
        popen = subprocess.Popen
        processes = []

        def spawn(args, **kwargs):
            self.assertEqual(args, ["stub", "batch", "extract", "--baseline", "file", "--recover-at", "75"])
            child = popen([sys.executable, "-u", "-c", PRELUDE + body], **kwargs)
            processes.append(child)
            return child

        with patch("blood_spider.subprocess.Popen", side_effect=spawn):
            session = Spider("stub", timeout=timeout).extract_session(baseline="file", recover_at=75)
        self.addCleanup(session.close)
        self.assertEqual(len(processes), 1)
        return session, processes[0]

    def check_closed(self, session, proc):
        self.assertIsNotNone(proc.returncode)
        self.assertTrue(all(stream.closed for stream in (proc.stdin, proc.stdout, proc.stderr)))
        session.close()
        with self.assertRaisesRegex(SpiderError, "closed"):
            session.extract("new")

    def test_reject_bad_frames(self):
        for response, expected in (
            (b'{broken}\n', "invalid extract reply"),
            (b'{"ok":true,"ok":false,"error":"x"}\n', "invalid extract reply"),
            (b'{"ok":true,"rows":[]}\n', "invalid extract reply"),
            (b'{"ok":false,"error":"x"}\ntrailing', "unexpected"),
            (b'{"ok":false,"error":"x"}\n{"ok":false,"error":"y"}\n', "unexpected"),
            (b'{"ok":false,"rows":[{"key":"0","ok":false,"data":{"a":42},"status":{"a":"drift"}}]}\n',
             "invalid extract reply"),
        ):
            with self.subTest(response=response):
                session, proc = self.worker(f"input(); sys.stdout.buffer.write({response!r}); sys.stdin.read()")
                with self.assertRaisesRegex(SpiderError, expected):
                    session.extract_many(["x"])
                self.check_closed(session, proc)

    def test_raw_replies_validate_frames_and_accumulate_failures(self):
        session, proc = self.worker("input(); print(failed); input(); print(good); sys.stdin.read()")
        self.assertEqual(session.extract_lines([""]), ['{"ok":false,"error":"no_rows"}'])
        self.assertEqual(session.extract("x")[0].data, {"x": 42})
        with self.assertRaisesRegex(SpiderError, "exit status"):
            session.close()
        self.check_closed(session, proc)
        session, proc = self.worker("input(); print(good.replace('42', 'null')); sys.stdin.read()")
        with self.assertRaisesRegex(SpiderError, "invalid extract reply"):
            session.extract_lines(["x"])
        self.check_closed(session, proc)

    def test_early_exit_and_incomplete_reply(self):
        for body in ("input()", "input(); sys.stdout.write('unfinished')"):
            with self.subTest(body=body):
                session, proc = self.worker(body)
                with self.assertRaisesRegex(SpiderError, "before the session ended"):
                    session.extract_many(["x"])
                self.check_closed(session, proc)

    def test_output_limit_applies_to_each_batch(self):
        with patch("blood_spider._MAX_OUTPUT", 100):
            session, proc = self.worker("for line in sys.stdin: print(good)")
            for _ in range(3):
                self.assertEqual(session.extract("x")[0].data, {"x": 42})
            with self.assertRaisesRegex(SpiderError, "output limit"):
                session.extract_many(["x", "y"])
            self.check_closed(session, proc)

    def test_exit_status_and_trailing_bytes(self):
        for body, message in (
            ("sys.exit(1)", "exit status"),
            ("print('test detail', file=sys.stderr); sys.exit(2)", "test detail"),
            ("print(good)", "unexpected"),
            ("sys.stdout.write('partial')", "unexpected"),
        ):
            with self.subTest(body=body):
                session, proc = self.worker("input(); print(good); sys.stdin.read(); " + body)
                self.assertEqual(session.extract("x")[0].data, {"x": 42})
                with self.assertRaisesRegex(SpiderError, message):
                    session.close()
                self.check_closed(session, proc)

    def test_first_failure_still_counts_at_exit(self):
        session, proc = self.worker("input(); print(failed); input(); print(good); sys.stdin.read()")
        self.assertEqual(session.extract_many([""]), [Page(False, error="no_rows")])
        self.assertEqual(session.extract("x")[0].data, {"x": 42})
        with self.assertRaisesRegex(SpiderError, "exit status"):
            session.close()
        self.check_closed(session, proc)

    def test_stalled_reader_writer_and_close(self):
        for body in ("time.sleep(30)", "input(); time.sleep(30)"):
            with self.subTest(body=body):
                session, proc = self.worker(body, timeout=0.25)
                with self.assertRaisesRegex(SpiderError, "timed out"):
                    session.extract("x" * 1000000)
                self.check_closed(session, proc)
        session, proc = self.worker("sys.stdin.read(); time.sleep(30)", timeout=0.25)
        with self.assertRaisesRegex(SpiderError, "timed out"):
            session.close()
        self.check_closed(session, proc)

    def test_large_interleaved_io(self):
        session, proc = self.worker("""
sys.stderr.write("e" * 200000)
for line in sys.stdin:
    print(good.replace('"x":42', '"x":"' + 'α' * 100000 + '"'))
""")
        with session:
            for _ in range(2):
                results = session.extract_many(["y" * 200000] * 3)
                self.assertEqual([r.unwrap()[0].data["x"] for r in results], ["α" * 100000] * 3)
        self.check_closed(session, proc)

    def test_excess_output_stops_before_newline(self):
        for pipe in ("stdout", "stderr"):
            with self.subTest(pipe=pipe), patch("blood_spider._MAX_OUTPUT", 4096):
                session, proc = self.worker(f"input(); sys.{pipe}.write('x' * 2000000); time.sleep(30)")
                with self.assertRaisesRegex(SpiderError, "output limit"):
                    session.extract("x")
                self.check_closed(session, proc)

    def test_context_exception_keeps_original_error(self):
        session, proc = self.worker("time.sleep(30)")
        with self.assertRaisesRegex(ValueError, "original"), session:
            raise ValueError("original")
        self.check_closed(session, proc)
