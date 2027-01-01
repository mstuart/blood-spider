import os
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

from blood_spider import Spider, SpiderError, _Pipes


class PipeLifetimeTest(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "uses raw POSIX pipe descriptors")
    def test_aborted_reader_cannot_consume_next_batch(self):
        # Pause a read after it takes the descriptor, before the system
        # call. The next Popen can reuse a prematurely closed descriptor.
        started, resume, done = threading.Event(), threading.Event(), threading.Event()
        received = []
        popen = subprocess.Popen

        def first(args, **kwargs):
            child = popen([sys.executable, "-c", "import sys; sys.stdin.read()"], **kwargs)
            fd = child.stdout.fileno()

            def delayed(size):
                started.set()
                try:
                    if resume.wait(5):
                        received.append(os.read(fd, size))
                    return b""
                finally:
                    done.set()

            child.stdout.read = delayed
            return child

        def second(args, **kwargs):
            code = """import sys; sys.stdin.read(); print('{"ok":true,"markdown":"fresh"}')"""
            child = popen([sys.executable, "-c", code], **kwargs)
            read = child.stdout.read

            def gated(size):
                resume.set()
                if not done.wait(5):
                    raise RuntimeError("first reader did not finish")
                return read(size)

            child.stdout.read = gated
            return child

        with patch("blood_spider.subprocess.Popen", side_effect=first):
            old = _Pipes(["stub", "batch", "markdown"], 5, batch=bytearray(b'"old"\n'))
        try:
            self.assertTrue(started.wait(5))
            with self.assertRaisesRegex(SpiderError, "timed out"):
                old.finish(time.monotonic())
            old.abort()
            with patch("blood_spider.subprocess.Popen", side_effect=second):
                self.assertEqual(Spider("stub", timeout=5).markdown("new"), "fresh")
            self.assertEqual(received, [b""])
        finally:
            resume.set()
            old.abort()
            old._join_pipes(time.monotonic() + 5)
        self.assertTrue(old.proc.stdout.closed)

    def test_tail_after_process_exit_still_has_to_frame_one_reply(self):
        popen = subprocess.Popen
        for tail in (b"\n", b"", b"\nextra"):
            with self.subTest(tail=tail):
                def spawn(args, **kwargs):
                    frame = b'{"ok":true,"markdown":"last"}' + tail
                    code = f"import sys; sys.stdin.read(); sys.stdout.buffer.write({frame!r})"
                    child = popen([sys.executable, "-c", code], **kwargs)
                    read = child.stdout.read

                    def delayed(size):
                        child.wait(timeout=5)
                        return read(size)

                    child.stdout.read = delayed
                    return child

                with patch("blood_spider.subprocess.Popen", side_effect=spawn):
                    client = Spider("stub", timeout=5)
                    if tail == b"\n":
                        self.assertEqual(client.markdown("one"), "last")
                    else:
                        with self.assertRaisesRegex(SpiderError, "newline-terminated"):
                            client.markdown("one")
