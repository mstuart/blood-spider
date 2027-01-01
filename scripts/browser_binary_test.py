"""Check browser test binary selection without Node, Chromium or any network."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import browser
import browser_smart
import session


class BrowserBinaryTest(unittest.TestCase):
    def test_session_runner_finds_the_checkout(self):
        self.assertEqual(session.ROOT, Path(__file__).resolve().parents[1])
        self.assertTrue((session.ROOT / "renderer/session.mjs").is_file())

    @patch("builtins.print")
    @patch("browser.check_capture")
    @patch("browser.check_smart")
    def test_both_suites_receive_the_same_path(self, smart, capture, _print):
        for argument, expected in ((sys.executable, str(Path(sys.executable).resolve())),
                                   ("--adapter-only", None)):
            with patch.object(sys, "argv", ["browser.py", argument]):
                browser.main()
            capture.assert_called_with(expected)
            smart.assert_called_with(expected)

    @patch.dict(browser_smart.ENV, SPIDER_BIN="/stale/spider")
    def test_cli_and_renderer_use_selected_binary(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            binary = str(Path(sys.executable).resolve())
            plan = root / "capture plan.json"
            # Python stands in for Spider and executes the browser subcommand.
            (root / "browser").write_text(
                'import os, sys\nprint(os.environ["SPIDER_BIN"], sys.argv[1], sep="\\n")\n',
                encoding="utf8")
            with patch.object(browser_smart, "ROOT", root):
                proc = browser_smart.run_browser(plan, binary, cli=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.splitlines(), [binary, str(plan)])

            with patch("subprocess.run") as run:
                browser_smart.run_browser(plan, binary, cli=False, chromium=False)
                self.assertEqual(run.call_args.args[0][0], "node")
                env = run.call_args.kwargs["env"]
                self.assertEqual(env["SPIDER_BIN"], binary)
                self.assertEqual(env["CHROMIUM_PATH"], "/missing")
                self.assertEqual(env["NO_PROXY"], "*")
            self.assertEqual(browser_smart.ENV["SPIDER_BIN"], "/stale/spider")


if __name__ == "__main__":
    unittest.main()
