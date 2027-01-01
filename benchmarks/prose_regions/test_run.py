"""Exercise the offline report and both prose modes on synthetic regions."""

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
from prose_regions import run

OK = run.ex.counts("a b c d".split(), "a b c d", "ok")
EMPTY = run.ex.counts([], "", "empty")
TIMEOUT = run.ex.counts([], "", "timeout")
COHORT = {
    k: [site, "", "", "", "", 4, "en", style, "level"]
    for k, site, style in zip("xyz", "aab", ("news", "news", "forum"), strict=True)
}
PRIOR = {
    k: {run.MAIN: EMPTY if k != "z" else OK, run.PEER: OK if k != "z" else EMPTY} for k in COHORT
}
ROWS = {
    "x": {"prose": OK, "prose_title": EMPTY},
    "y": {"prose": OK, "prose_title": OK},
    "z": {"prose": TIMEOUT, "prose_title": OK},
}


class ProseRegions(unittest.TestCase):
    def report(self):
        return run.report("spider 0.56.0", run.digest("first"), deepcopy(ROWS), PRIOR, COHORT)

    def test_site_weighting_and_coverage(self):
        summary = self.report()["summary"]
        self.assertEqual((summary["pages"], summary["sites"]), (3, 2))
        prose = summary["readers"]["prose"]
        self.assertEqual(prose["statuses"], {"ok": 2, "empty": 0, "timeout": 1, "error": 0})
        self.assertEqual(prose["zero_tokens"], 1)
        self.assertEqual(summary["by_style"]["news"]["sites"], 1)
        self.assertEqual(summary["by_style"]["forum"]["pages"], 1)
        for metric in ("word", "four"):
            self.assertEqual(prose[metric], {"site_f1": 0.5, "page_f1": 2 / 3})
            paired = summary["paired"]
            self.assertEqual(paired["prose_minus_" + run.PEER][metric]["tied"], 3)
            self.assertEqual(
                paired["prose_minus_" + run.MAIN][metric],
                {"site_difference": 0, "page_difference": 1 / 3, "better": 2, "worse": 1, "tied": 0},
            )
            self.assertEqual(paired["prose_title_minus_prose"][metric]["site_difference"], 0.25)
            news = summary["by_style"]["news"]["paired"]["prose_title_minus_prose"][metric]
            self.assertEqual(news["site_difference"], -0.5)

    def test_reject_drift_and_invalid_counts(self):
        saved = self.report()
        run.verify(saved, PRIOR, COHORT)
        for field, value in (
            ("version", "spider 0.57.0"),
            ("binary_sha256", run.digest("another")),
            ("source_sha256", run.digest("wrong")),
            ("summary", {}),
            ("rows_sha256", run.digest("other")),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                run.verify({**saved, field: value}, PRIOR, COHORT)
        for row in (
            [*OK[:4], run.digest("A B C D")],
            [4, 4, 2, *OK[3:]],
            [4, 3, 0, *OK[3:]],
            [True, 0, 0, *OK[3:]],
            [*OK[:3], "error", OK[4]],
        ):
            modified = deepcopy(saved)
            modified["rows"]["x"]["prose"] = row
            with self.subTest(row=row), self.assertRaises(ValueError):
                run.verify(modified, PRIOR, COHORT)
        saved["summary"]["by_style"]["news"]["sites"] = True
        with self.assertRaises(ValueError):
            run.verify(saved, PRIOR, COHORT)

    def test_cli_statuses(self):
        for code, output, status in (
            (0, b"a b c d", "ok"),
            (0, b" \n", "empty"),
            (1, b"", "empty"),
            (1, b"partial", "error"),
            (2, b"", "error"),
            (-9, b"", "error"),
        ):
            proc = subprocess.CompletedProcess([], code, output)
            with self.subTest(code=code, output=output), patch.object(subprocess, "run", return_value=proc):
                row = run.observe("bin", "page", [], "a b c d".split(), None)
                self.assertEqual(row, OK if status == "ok" else [0, 0, 0, status, run.digest("")])
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("bin", 30)):
            self.assertEqual(run.observe("bin", "page", [], [], None), TIMEOUT)

    def test_measure_verify_replay_and_infrastructure_failure(self):
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            binary = Path(tmp) / "spider"
            saved = Path(tmp) / "result.json"
            binary.write_bytes(b"first")
            flags = ["--spider", str(binary), "--full", "fixture"]
            inputs = [(k, "secret " + k, "a b c d".split()) for k in COHORT]
            pins = dict.fromkeys(("lxml", "markdown-it-py", "mdurl"), "1")
            plan = {"python": run.platform.python_version(), "packages": pins}

            def invoke(mode, response=b"a b c d", name="spider 0.56.0"):
                argv = ["run.py", mode, str(saved)] + ([] if mode == "--verify" else flags)
                calls = []

                def cli(command, **kwargs):
                    self.assertEqual(kwargs["timeout"], 30)
                    self.assertEqual(command[:2], [binary, "prose"])
                    calls.append((command[2].read_text(), command[3:]))
                    if isinstance(response, Exception):
                        raise response
                    return subprocess.CompletedProcess(command, 0, response)

                with (
                    patch.object(sys, "argv", argv),
                    patch.object(run, "baseline", return_value=({"retained": COHORT}, PRIOR)),
                    patch.object(run, "version", return_value="1"),
                    patch.object(run.ex, "protocol", return_value=plan),
                    patch.object(run.ex, "engine", return_value=None),
                    patch.object(run.ex, "inputs", return_value=inputs),
                    patch.object(subprocess, "check_output", return_value=name),
                    patch.object(subprocess, "run", side_effect=cli),
                ):
                    run.main()
                return calls

            for failure in (OSError("cannot start"), ValueError("projection failed")):
                with self.assertRaises(type(failure)) as exc:
                    invoke("--measure", failure)
                self.assertIn("region x", exc.exception.__notes__[0])
                self.assertFalse(saved.exists())
            args = ["--markdown", "--large-file"]
            calls = [(source, a) for _, source, _ in inputs for a in (args, [*args, "--include-title"])]
            self.assertEqual(invoke("--measure"), calls)
            self.assertNotIn("secret", saved.read_text())
            self.assertNotIn("a b c d", saved.read_text())
            with self.assertRaisesRegex(ValueError, "new report"):
                invoke("--measure")
            binary.write_bytes(b"another")
            self.assertEqual(invoke("--verify"), [])
            self.assertEqual(invoke("--replay", name="spider 0.57.0"), calls)
            with self.assertRaisesRegex(ValueError, "digest changed"):
                invoke("--replay", b"A B C D")
            data = json.loads(saved.read_text())
            data["summary"]["pages"] = 2
            saved.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "report drift"):
                invoke("--verify")


if __name__ == "__main__":
    unittest.main()
