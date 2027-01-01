"""Synthetic region reports and command-line round trips with the standard library."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import development as dev

OK = dev.ex.counts("a b c d".split(), "a b c d", "ok")
EMPTY = dev.ex.counts([], "", "empty")
TIMEOUT = dev.ex.counts([], "", "timeout")
COHORT = {k: [site, "", "", "", "", 4] for k, site in zip("xyz", "aab", strict=True)}
PRIOR = {
    k: {"candidate": EMPTY if k != "z" else OK, "trafilatura": OK if k != "z" else EMPTY}
    for k in COHORT
}


class Development(unittest.TestCase):
    def report(self, changes):
        return dev.report("spider 0.37.0", dev.digest("binary"), changes, PRIOR, COHORT)

    def test_focus_keeps_mode_separate_and_counts_timeouts(self):
        binary = Path("/local/spider")
        page = Path("saved.html")
        result = dev.report("spider 0.62.0", dev.digest("binary"), {}, PRIOR, COHORT, focus=True)
        self.assertEqual(result["mode"], "--focus")
        self.assertNotIn("mode", self.report({}))
        with patch.object(dev.subprocess, "run", side_effect=dev.subprocess.TimeoutExpired("cmd", 10)) as run:
            self.assertEqual(dev.observe_markdown(binary, page, [], None, focus=True), TIMEOUT)
            self.assertEqual(run.call_args.args[0], [binary, "markdown", page, "--focus", "--large-file"])
        self.assertEqual(dev.ex.FLAGS, ["--main", "--large-file"])
        with patch.object(dev, "sleep"), patch.object(dev.subprocess, "run", side_effect=BlockingIOError("host cannot spawn")):
            with self.assertRaises(BlockingIOError):
                dev.observe_markdown(binary, page, [], None, focus=True)

    def test_launch_retry_never_retries_the_reader(self):
        response = dev.subprocess.CompletedProcess([], 2, stdout=b"")
        with patch.object(dev, "sleep"), patch.object(dev.subprocess, "run", side_effect=[BlockingIOError(), response]) as run:
            self.assertEqual(dev.observe_markdown("spider", "saved.html", [], None)[3], "error")
            self.assertEqual(run.call_count, 2)
            self.assertEqual(run.call_args.args[0][-2:], ["--main", "--large-file"])

    def test_site_weighting_failures_and_hit_counts(self):
        summary = self.report({"x": OK, "y": OK, "z": TIMEOUT})["summary"]
        candidate = summary["readers"]["candidate"]
        self.assertEqual((summary["pages"], summary["sites"]), (3, 2))
        self.assertEqual(candidate["statuses"]["timeout"], 1)
        self.assertEqual(candidate["zero_tokens"], 1)
        paired = summary["candidate_minus"]["spider_0.33.0"]
        for metric in ("word", "four"):
            self.assertEqual(candidate[metric], {"site_f1": 0.5, "page_f1": 2 / 3})
            self.assertEqual(paired[metric]["site_difference"], 0)
            self.assertEqual(paired[metric]["page_difference"], 1 / 3)
            self.assertEqual(paired[metric]["better"], 2)
            self.assertEqual(paired[metric]["worse"], 1)
        self.assertEqual(paired["four_hits"]["gained"], 2)
        self.assertEqual(paired["word_hits"]["lost"], 4)
        self.assertEqual(paired["length"]["decreased_pages"], 1)
        self.assertEqual(summary["candidate_minus"]["trafilatura_2.4.0"]["word"]["tied"], 3)

    def test_more_output_can_lose_hits(self):
        longer = dev.ex.counts("a b c d".split(), "a b c e f", "ok")
        paired = self.report({"z": longer})["summary"]["candidate_minus"]["spider_0.33.0"]
        self.assertEqual(paired["length"]["gained"], 1)
        self.assertEqual(paired["word_hits"]["lost"], 1)
        self.assertEqual(paired["word"]["worse"], 1)

    def test_invalid_changes(self):
        for changes in (
            {"unknown": OK},
            {"x": EMPTY},
            {"z": [4, 3, 0, *OK[3:]]},
            {"x": [True, 0, 0, *OK[3:]]},
            {"x": [4, 3, 1, *OK[3:]]},
            {"x": [5, 5, 1, *OK[3:]]},
            {"x": [*OK[:3], "error", OK[4]]},
            {"x": [0, 0, 0, "ok", EMPTY[4]]},
            {"x": [*OK[:4], "bad"]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.report(changes)

    def test_cli_checks_all_digests_and_allows_new_binary(self):
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            binary = Path(tmp) / "spider"
            saved = Path(tmp) / "result.json"
            baseline = ({"retained": COHORT}, PRIOR)
            flags = ["--spider", str(binary), "--full", "fixture"]
            binary.write_bytes(b"first")
            rows = {"x": EMPTY, "y": TIMEOUT, "z": [*OK[:4], dev.digest("A B C D")]}

            def invoke(mode, name="spider 0.37.0"):
                argv = ["development.py", mode, str(saved)] + ([] if mode == "--verify" else flags)
                pins = dict.fromkeys(("lxml", "markdown-it-py", "mdurl"), "1")
                plan = {"python": dev.platform.python_version(), "packages": pins}
                with (
                    patch.object(sys, "argv", argv),
                    patch.object(dev, "baseline", return_value=baseline),
                    patch.object(dev, "version", return_value="1"),
                    patch.object(dev.ex, "protocol", return_value=plan),
                    patch.object(dev.ex, "engine", return_value=None),
                    patch.object(dev.ex, "inputs", return_value=[(k, k, []) for k in rows]),
                    patch.object(dev, "observe_markdown", side_effect=rows.values()),
                    patch.object(dev.subprocess, "check_output", return_value=name),
                ):
                    dev.main()

            invoke("--run")
            with self.assertRaisesRegex(ValueError, "new report"):
                invoke("--run")
            data = json.loads(saved.read_bytes())
            self.assertEqual(data["changes"], {"y": TIMEOUT, "z": rows["z"]})
            binary.write_bytes(b"other")
            invoke("--verify")
            invoke("--replay", "spider 0.38.0")
            rows["z"] = OK
            with self.assertRaisesRegex(ValueError, "digest changed"):
                invoke("--replay")
            rows["x"] = rows.pop("x")
            with self.assertRaisesRegex(ValueError, "page order"):
                invoke("--replay")
            data["changes"]["z"][4] = dev.digest("another")
            saved.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "report drift"):
                invoke("--verify")


if __name__ == "__main__":
    unittest.main()
