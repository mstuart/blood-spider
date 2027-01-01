"""Synthetic reader checks. Set SPIDER_043 to smoke-test the three installed readers."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from technical import drivers

SPIDER = ["spider", "prose", "INPUT", "--large-file"]
ARTICLE = """<html><head><meta charset="utf-8"></head><body><article>
<p>A café near the station serves breakfast every day of the week, even on holidays.
The baker prepares a fresh batch of bread before the first train arrives.</p>
<p>While waiting for a train, commuters often stop by to read the paper and share a
pot of tea. The station clock is visible through the large windows.</p>
</article><script>document.body.textContent = "Unexpected"</script></body></html>""".encode()


class Drivers(unittest.TestCase):
    def test_preflight(self):
        with (
            patch.object(subprocess, "check_output", return_value=b"spider 0.43.0\n") as version,
            patch.object(drivers.shutil, "which", return_value="/bin/node"),
            patch.object(drivers, "run", return_value=("empty", "")) as probe,
        ):
            binary = Path("/bin/spider")
            commands = drivers.commands(binary)
            self.assertEqual(commands["spider"], [str(binary.resolve()), *SPIDER[1:]])
            self.assertEqual(commands["trafilatura"][0], sys.executable)
            self.assertEqual(commands["readability"][0], "/bin/node")
            self.assertEqual([call.args[0] for call in probe.call_args_list],
                             [commands["trafilatura"], commands["readability"]])
            probe.return_value = ("error", "")
            with self.assertRaisesRegex(ValueError, "trafilatura"):
                drivers.commands(binary)
            version.return_value = b"spider 0.42.0"
            with self.assertRaisesRegex(ValueError, "Spider"):
                drivers.commands(binary)

    def test_file_and_stdin_get_the_same_bytes(self):
        def capture(args, **kwargs):
            self.assertEqual(kwargs["timeout"], 10)
            if args[0] == "spider":
                self.assertEqual(args, ["spider", "prose", args[2], "--large-file"])
                self.assertEqual(Path(args[2]).read_bytes(), ARTICLE)
                self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            else:
                self.assertEqual(kwargs["input"], ARTICLE)
            return subprocess.CompletedProcess(args, 0, "café\n".encode(), b"")

        with patch.object(subprocess, "run", side_effect=capture) as cli:
            for command in (SPIDER, ["peer"]):
                self.assertEqual(drivers.run(command, ARTICLE), ("ok", "café\n"))
            self.assertFalse(Path(cli.call_args_list[0].args[0][2]).exists())

    def test_failures_have_no_text(self):
        for command, rc, out, err, status in (
            (SPIDER, 1, b"", b"", "empty"),
            (SPIDER, 1, b"partial", b"", "error"),
            (SPIDER, 2, b"", b"cannot parse prose (ExtractError.Limit)", "rejected"),
            (SPIDER, 2, b"", b"cannot read", "error"),
            (["peer"], 1, b"", b"", "error"),
            (["peer"], 0, b" \n", b"", "empty"),
            (["peer"], 0, b"partial\xff", b"", "error"),
        ):
            proc = subprocess.CompletedProcess(command, rc, out, err)
            with self.subTest(proc=proc), patch.object(subprocess, "run", return_value=proc):
                self.assertEqual(drivers.run(command, ARTICLE), (status, ""))
        timeout = subprocess.TimeoutExpired(SPIDER, 10, output=b"partial")
        with patch.object(subprocess, "run", side_effect=timeout) as cli:
            self.assertEqual(drivers.run(SPIDER, ARTICLE), ("timeout", ""))
            self.assertFalse(Path(cli.call_args.args[0][2]).exists())

    def test_input_limits(self):
        with patch.object(subprocess, "run") as cli:
            for raw in (b"bad\xff", b"A" * (4 * 1024**2 + 1)):
                self.assertEqual(drivers.run(SPIDER, raw), ("rejected", ""))
            cli.assert_not_called()

    @unittest.skipUnless(os.environ.get("SPIDER_043"), "requires Spider 0.43.0 and both peers")
    def test_readers(self):
        for name, command in drivers.commands(Path(os.environ["SPIDER_043"])).items():
            with self.subTest(name=name):
                status, text = drivers.run(command, ARTICLE)
                self.assertEqual(status, "ok")
                self.assertIn("café", text)
                self.assertNotIn("Unexpected", text)


if __name__ == "__main__":
    unittest.main()
