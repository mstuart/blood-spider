"""Test the publisher prose comparison with synthetic commands and references."""

import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from publishers import prose as run
from webmain.run import digest

EXACT = [4, 4, 1, "ok", digest("a b c d")]
EMPTY = [0, 0, 0, "empty", digest("")]
BINARIES = {"text": "new", "markdown": "new", run.BASELINE: "old"}


class Native(unittest.TestCase):
    def test_inputs_and_projection(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.html"
            commands = []

            def fake(cmd, **kwargs):
                commands.append(cmd)
                self.assertEqual(kwargs, dict(cwd=path.parent, stdin=subprocess.DEVNULL, capture_output=True,
                                              timeout=30))
                self.assertEqual(path.read_bytes(), b"saved input")
                path.write_bytes(b"replace me")
                return subprocess.CompletedProcess(cmd, 0, stdout=b"a b c d")

            inputs = [("private-id", "saved input", "a b c d".split())]
            with patch.object(subprocess, "run", fake), patch("webmain.run.plain", return_value="a") as render:
                rows = run.collect(inputs, BINARIES, path, "md")
                render.assert_called_once_with("a b c d", "md")
            self.assertEqual(commands, [
                ["new", "prose", path, "--large-file"],
                ["new", "prose", path, "--large-file", "--markdown"],
                ["old", "article", path, "--large-file", "--text"],
            ])
            page = rows["private-id"]
            self.assertEqual(page["text"], EXACT)
            self.assertEqual(page["markdown"], [1, 1, 0, "ok", EXACT[4]])
            self.assertEqual(page[run.BASELINE], EXACT)

    def test_keep_failures_and_raw_digests(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.html"
            failures = [
                (0, b"\xff", b"", "error"), (2, b"partial", b"", "error"),
                (1, b"", b"", "empty"), (0, b" ", b"", "empty"),
                (2, b"", b"expected a regular file of at most 4194304 bytes", "size"),
            ]
            for code, output, err, expected in failures:
                proc = subprocess.CompletedProcess([], code, stdout=output, stderr=err)
                with patch.object(subprocess, "run", return_value=proc):
                    status, raw = run.observe("new", "text", path, b"x")
                    self.assertEqual(run.followup.score([], status, raw, None),
                                     [0, 0, 0, expected, digest(output)])
            timeout = subprocess.TimeoutExpired("new", 30, output=b"partial")
            with patch.object(subprocess, "run", side_effect=timeout):
                self.assertEqual(run.observe("new", "text", path, b"x"), ("timeout", b"partial"))

    def test_replay_checks_every_reader(self):
        rows = {"key": {"text": EXACT, "markdown": EMPTY, run.BASELINE: EXACT}}
        with patch.object(run.followup, "html_only", return_value={"key": b"x"}):
            for final in (("ok", b"a b c d"), ("error", b"a b c d"), ("ok", b"a b c d\n")):
                results = [("ok", b"a b c d"), ("empty", b""), final]
                with patch.object(run, "observe", side_effect=results) as observe:
                    if final == results[0]:
                        run.replay({"rows": rows}, None, {}, BINARIES, "file")
                    else:
                        with self.assertRaises(ValueError):
                            run.replay({"rows": rows}, None, {}, BINARIES, "file")
                    observe.assert_called_with("old", run.BASELINE, "file", b"x")


class Reports(unittest.TestCase):
    def setUp(self):
        self.cohort = {k: [site, "", "", "", "", 4] for k, site in (("a", "x"), ("b", "x"), ("c", "y"))}
        self.rows = {k: {"text": EXACT, "markdown": EMPTY, run.BASELINE: EXACT} for k in self.cohort}
        self.rows["c"]["text"] = [0, 0, 0, "ok", digest("...")]
        empty = {k: EMPTY for k in self.cohort}
        self.refs = {"spider_037_article_default": empty, "spider_037_markdown": empty,
                     "trafilatura_markdown": {k: EXACT for k in self.cohort}}
        self.identity = digest("binary"), "spider 0.39.0"
        pin = run.compare.commitment(run.followup.column(self.rows, run.BASELINE))
        self.enterContext(patch.object(run, "LARGE_ROWS", pin))
        self.saved = run.report(self.identity, self.rows, self.cohort, self.refs)

    def test_paired_comparisons(self):
        text = self.saved["summary"]["text"]
        self.assertEqual(text["site_f1"], 0.5)
        self.assertEqual(text["page_four"], 2 / 3)
        self.assertEqual(text["zero_tokens"], 1)
        self.assertEqual(text["statuses"]["ok"], 3)
        self.assertEqual(self.saved["summary"]["markdown"]["statuses"]["empty"], 3)
        for name in (*self.refs, run.BASELINE):
            paired = text["paired"]["candidate_minus_" + name]
            expected = -0.5 if name in ("trafilatura_markdown", run.BASELINE) else 0.5
            self.assertEqual(paired["site_difference"], expected)
            self.assertEqual(paired["four"]["site_difference"], expected)

    def test_report_verification_and_drift(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "report"
            path.write_text(json.dumps(self.saved))
            self.assertEqual(run.verify(path, self.cohort, self.refs), self.saved)
            for mutate in (
                lambda r: r["rows"].pop("a"),
                lambda r: r["rows"]["a"].pop("text"),
                lambda r: r["rows"]["a"].update(text=[4, 1, 1, "ok", digest("x")]),
                lambda r: r["rows"]["a"].update(text=[0, 0, 0, "projection_error", digest("x")]),
                lambda r: r["rows"]["a"].update(text=EMPTY),
                lambda r: r["rows"]["a"].update({run.BASELINE: EMPTY}),
                lambda r: r["summary"]["text"].update(site_f1=0),
                lambda r: r.update(v037_sha256=digest("other")),
                lambda r: r.update(baseline_binary_sha256=digest("other")),
                lambda r: r.update(extra=True),
            ):
                changed = deepcopy(self.saved)
                mutate(changed)
                path.write_text(json.dumps(changed))
                with self.assertRaises(ValueError):
                    run.verify(path, self.cohort, self.refs)

    def test_against_matches_each_mode(self):
        with TemporaryDirectory() as tmp:
            old = Path(tmp) / "old"
            new = Path(tmp) / "new"
            new.write_text(json.dumps(self.saved))
            rows = {k: {"text": EMPTY, "markdown": EXACT, run.BASELINE: EXACT} for k in self.cohort}
            old.write_text(json.dumps(run.report(self.identity, rows, self.cohort, self.refs)))
            argv = ["prose.py", "--verify", str(new), "--against", str(old)]
            data = {"retained": self.cohort}
            with patch.object(run, "baselines", return_value=(data, self.refs)), patch.object(sys, "argv", argv):
                with redirect_stdout(io.StringIO()) as stdout:
                    run.main()
            out = json.loads(stdout.getvalue())
            for mode, delta in (("text", 0.5), ("markdown", -1)):
                self.assertEqual(out[mode]["paired"]["candidate_minus_earlier"]["site_difference"], delta)
            self.assertEqual(json.loads(new.read_bytes()), self.saved)


if __name__ == "__main__":
    unittest.main()
