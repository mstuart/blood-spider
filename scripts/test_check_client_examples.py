"""Exercise the release example checker using only Python and loopback HTTP."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_client_examples import blocks, check_crawl, check_focus, check_prose, client_example


# Simulate a client so the checker can be tested without building any packages.
CLIENT = """
from http.client import HTTPConnection
from urllib.parse import urlsplit

url = "https://example.org/catalog/"
origin = urlsplit(url)

def fetch(path):
    connection = HTTPConnection(origin.hostname, origin.port, timeout=5)
    try:
        connection.request("GET", path)
        return connection.getresponse().read()
    finally:
        connection.close()

fetch("/robots.txt")
seed = fetch(origin.path)
print(0, 200, url, len(seed))
item = fetch(origin.path + "item")
print(1, 200, url + "item", len(item))
"""


PROSE_OUTPUT = """rejected limit
empty 0
ok The ferry leaves the east pier every half hour.
Last crossing
Check the timetable before you leave.
The ferry leaves the west pier every half hour.
Last crossing
Check the timetable before you leave.
The ferry leaves the **north pier** every half hour.

## Last crossing

Check the timetable before you leave.
"""


class ClientExamplesTest(unittest.TestCase):
    def check(self, source=CLIENT, *, unbuffered=True):
        command = [sys.executable, "-I", "-B"]
        if unbuffered:
            command.append("-u")
        with tempfile.TemporaryDirectory() as temp:
            check_crawl(Path(temp), os.environ, source, "crawl.py", command + ["crawl.py"],
                        gate_timeout=2 if unbuffered else 0.1)

    def test_streams_seed_and_product(self):
        self.check()

    def test_rejects_seed_buffered_until_exit(self):
        with self.assertRaisesRegex(ValueError, "did not stream the seed"):
            self.check(unbuffered=False)

    def test_rejects_unexpected_request_or_output(self):
        for extra in ('fetch("/other")', 'print("unexpected")'):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "unexpected crawl"):
                self.check(CLIENT + extra)

    def test_checks_exit_after_valid_pages(self):
        with self.assertRaises(subprocess.CalledProcessError) as error:
            self.check(CLIENT + "raise SystemExit(2)")
        self.assertEqual(error.exception.returncode, 2)

    def test_rejects_changed_or_extra_url_before_execution(self):
        for source in (CLIENT.replace("example.org", "example.test"), CLIENT + '# http://other.test/'):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "catalog URL"):
                self.check(source)

    def test_prose_uses_release_clients_and_a_valid_large_frame(self):
        run = Mock(return_value=PROSE_OUTPUT)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work / "src").mkdir()
            wheel = "# load the wheel\n"
            check_prose(work, wheel, run)
            large = (work / "large.html").read_bytes()
            self.assertGreater(len(large), 2 * 1024**2)
            self.assertLess(len(json.dumps(large.decode()).encode()) + 1, 4 * 1024**2)
            self.assertTrue(large.startswith(b"<!--"))
            story = (work / "story.html").read_bytes()
            self.assertEqual(large.split(b"-->", 1)[1], story.replace(b"east", b"north"))
            python = (work / "prose.py").read_text()
            self.assertTrue(python.startswith(wheel))
            compile(python, "prose.py", "exec")
            self.assertIn('from "blood-spider"', (work / "prose.mjs").read_text())
            self.assertIn("use blood_spider::", (work / "src/main.rs").read_text())
            self.assertEqual([call.args for call in run.call_args_list], [
                (sys.executable, "-I", "-S", "-B", "prose.py"),
                ("node", "prose.mjs"),
                ("cargo", "run", "--quiet", "--offline"),
            ])

    def test_prose_rejects_changed_status_stale_output_or_lost_markdown(self):
        for index, (filename, before, after) in enumerate([
            ("prose.py", "rejected limit", "empty 0"),
            ("prose.mjs", "west", "east"),
            ("src/main.rs", "**north pier**", "north pier"),
        ]):
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as temp:
                work = Path(temp)
                (work / "src").mkdir()
                run = Mock(side_effect=[PROSE_OUTPUT] * index + [PROSE_OUTPUT.replace(before, after)])
                with self.assertRaisesRegex(ValueError, filename):
                    check_prose(work, "", run)

    def test_check_main_and_focus_separately(self):
        example = client_example("python", "python", "Read a mixed layout")
        self.assertIn("markdown_session(focus=True)", example)
        main = client_example("python", "python", "Reuse a Markdown worker")
        self.assertNotIn("focus=True", main)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work / "src").mkdir()
            broad = "More trips\n"
            focused = "| Fish market | West Pier |\n"
            correct = f"{broad}\n{focused}\nEmpty Markdown\n"
            cases = [broad, focused, correct, correct, correct]
            check_focus(work, "", Mock(side_effect=cases), "spider")
            self.assertEqual((work / "focus.py").read_text(encoding="utf8"), example)
            for index, language in enumerate(("python", "javascript", "rust"), 2):
                for wrong in (correct.replace(focused, broad), correct.removesuffix("Empty Markdown\n")):
                    replies = cases.copy()
                    replies[index] = wrong
                    with self.assertRaisesRegex(ValueError, f"{language} mixed-page"):
                        check_focus(work, "", Mock(side_effect=replies), "spider")
            with self.assertRaisesRegex(ValueError, "fixture"):
                check_focus(work, "", Mock(side_effect=[broad, broad]), "spider")

    def test_offline_examples_still_extract(self):
        python, node, rust = blocks()
        compile(python, "example.py", "exec")
        self.assertIn('from "blood-spider"', node)
        self.assertIn("extract_session", rust)
        for subject in ("Markdown", "JSON-LD"):
            for language, fence in (("python", "python"), ("javascript", "js"), ("rust", "rust")):
                self.assertIn("session", client_example(language, fence, f"Reuse a {subject} worker"))


if __name__ == "__main__":
    unittest.main()
