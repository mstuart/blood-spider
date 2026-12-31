"""Synthetic tests for the Russian news comparison. No reader packages or corpora required."""

import io
import json
import multiprocessing
import os
import subprocess
import sys
import tarfile
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ispras
from ispras import compare as ex


def record(site, key, count=4):
    raw = ex.digest(key)
    return [site, raw, raw, ex.digest(key + "text"), ex.digest(key + "words"), count, 100]


def failure(status):
    return [0, 0, 0, status, ex.digest("")]


class Statistics(unittest.TestCase):
    def setUp(self):
        self.cohort = {k: record(site, k) for k, site in (("x", "b"), ("y", "b"), ("z", "a"))}
        self.data = {"retained": self.cohort, "order": ex.commitment(list(self.cohort))}
        self.rows = {}
        for key in self.cohort:
            exact = [4, 4, 1, "ok", ex.digest("one two three four")]
            self.rows[key] = {
                "candidate_text": exact if key != "z" else failure("empty"),
                "trafilatura_text": exact if key == "z" else failure("timeout"),
                "previous_text": [4, 4, 0, "ok", ex.digest("four three two one")],
                "candidate_md": failure("error"),
                "trafilatura_md": exact,
            }

    def test_paired_site_means(self):
        summary = ex.summarize(self.rows, self.cohort)
        candidate = summary["readers"]["candidate_text"]
        self.assertEqual(candidate["page_f1"], 2 / 3)
        self.assertEqual(candidate["site_f1"], 0.5)
        self.assertEqual(candidate["site_four"], 0.5)
        self.assertEqual(candidate["statuses"], dict(ok=2, empty=1, timeout=0, error=0, size_rejection=0))
        self.assertEqual(candidate["zero_tokens"], 1)
        paired = summary["paired"]
        primary = paired["candidate_text_minus_trafilatura_text"]
        self.assertEqual(primary["site_difference"], 0)
        self.assertEqual(primary["page_difference"], 1 / 3)
        self.assertEqual(primary["paired95"], [-1, 1])
        self.assertEqual(primary["better"], 2)
        self.assertEqual(primary["sites"], dict(better=1, worse=1, tied=0))
        secondary = paired["candidate_text_minus_previous_text"]
        self.assertEqual(secondary["site_difference"], -0.5)
        self.assertEqual(secondary["four"]["site_difference"], 0.5)
        self.assertEqual(secondary["tied"], 2)
        self.assertEqual(paired["candidate_md_minus_trafilatura_md"]["site_difference"], -1)

    def test_numerical_sort_seed_and_ranks(self):
        points = [(i - 12) ** 3 for i in reversed(range(23))]
        self.assertEqual(ex.interval(points), [-9048 / 23, 2384 / 23])
        self.assertEqual(ex.interval([-1.0]), [-1, -1])

    def test_report_integrity(self):
        report = ex.report(self.rows, self.data, b"freeze")
        ex.verify(report, self.data, b"freeze")
        with self.assertRaisesRegex(ValueError, "order"):
            ex.report(dict(reversed(self.rows.items())), self.data, b"freeze")
        with self.assertRaisesRegex(ValueError, "drift"):
            ex.verify(report, self.data, b"different")
        changed = json.loads(json.dumps(report))
        changed["summary"]["readers"]["candidate_text"]["statuses"]["timeout"] = False
        with self.assertRaisesRegex(ValueError, "drift"):
            ex.verify(changed, self.data, b"freeze")
        report["rows"]["x"]["candidate_text"][4] = ex.digest("changed")
        with self.assertRaisesRegex(ValueError, "drift"):
            ex.verify(report, self.data, b"freeze")

    def test_bad_observations(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            ex.summarize({"x": self.rows["x"]}, self.cohort)
        with self.assertRaisesRegex(ValueError, "unordered"):
            ex.summarize({**self.rows, "x": dict(reversed(self.rows["x"].items()))}, self.cohort)
        for value in (
            [True, 0, 0, "ok", ex.digest("x")],
            [1, 2, 0, "ok", ex.digest("x")],
            [4, 3, 1, "ok", ex.digest("x")],
            [4, 4, 2, "ok", ex.digest("x")],
            [0, 0, 0, "ok", ex.digest("")],
            [4, 4, 1, "error", ex.digest("")],
            [0, 0, 0, "timeout", ex.digest("x")],
            failure("size_rejection"),
            failure("dropped"),
            [4, 4, 1, "ok", "bad"],
        ):
            self.rows["x"]["candidate_text"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                ex.summarize(self.rows, self.cohort)


class Reader(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "page.html"
        self.path.write_text("<p>А А Б В</p>")
        self.paths = {"candidate": "new", "previous": "old"}
        self.words = ["а", "а", "б", "в"]

    def observe(self, name="candidate_text", extract=None):
        return ex.observe(name, self.paths, extract, self.path, self.words, "parser")

    def test_exact_commands_and_projection(self):
        result = subprocess.CompletedProcess([], 0, "А А Б В\n".encode(), b"")
        with patch.object(subprocess, "run", return_value=result) as cli:
            for name, binary, verb, tail in (
                ("candidate_text", "new", "prose", []),
                ("previous_text", "old", "article", ["--text"]),
                ("candidate_md", "new", "prose", ["--markdown"]),
            ):
                with patch("webmain.run.plain", return_value="А Б") as project:
                    row = self.observe(name)
                cli.assert_called_with(
                    [binary, verb, self.path, "--large-file", *tail], capture_output=True, timeout=30
                )
                self.assertEqual(row[:3], [2, 2, 0] if tail == ["--markdown"] else [4, 4, 1])
                self.assertEqual(row[4], ex.digest(result.stdout))
                self.assertEqual(project.call_count, int(name.endswith("_md")))

    def test_failures_and_actual_limit(self):
        for rc, stdout, status in ((1, b"", "empty"), (1, b"x", "error"), (0, b"\xff", "error")):
            with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], rc, stdout, b"")):
                self.assertEqual(self.observe(), failure(status))
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("spider", 30)):
            self.assertEqual(self.observe(), failure("timeout"))
        result = subprocess.CompletedProcess([], 2, b"", b"expected a regular file of at most 4194304 bytes")
        with patch.object(subprocess, "run", return_value=result):
            with self.path.open("wb") as page:
                page.truncate(ex.LIMIT)
                self.assertEqual(self.observe(), failure("error"))
                page.truncate(ex.LIMIT + 1)
                self.assertEqual(self.observe(), failure("size_rejection"))

    @unittest.skipUnless(sys.platform == "linux", "requires fork")
    def test_peer_flags_and_fork_cleanup(self):
        parent = os.getpid()
        before = multiprocessing.active_children()
        for name, fmt in (("trafilatura_text", "txt"), ("trafilatura_md", "markdown")):
            def extract(html, **options):
                self.assertNotEqual(os.getpid(), parent)
                self.assertEqual(options, dict(output_format=fmt, include_comments=False))
                self.assertEqual(html, self.path.read_text())
                return "А А Б В"

            with patch("webmain.run.plain", return_value="А Б"):
                row = self.observe(name, extract)
            self.assertEqual(row[:3], [4, 4, 1] if fmt == "txt" else [2, 2, 0])
        with patch.object(ex.regions, "TIMEOUT", 0.05):
            self.assertEqual(self.observe(name, lambda *a, **kw: time.sleep(5)), failure("timeout"))
        self.assertEqual(self.observe(name, lambda *a, **kw: os._exit(9)), failure("error"))
        self.assertEqual(multiprocessing.active_children(), before)


class Workflow(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        here = self.root / "ispras"
        here.mkdir()
        (self.root / "articles").mkdir()
        (self.root / "articles/requirements.txt").write_text("trafilatura==2.4.0\n")
        (here / "PROTOCOL.md").write_text("plan")
        (here / "screen.py").write_text("selection")
        files = ("manifest.json", "PROTOCOL.md", "screen.py", "../articles/requirements.txt")
        self.enterContext(patch.multiple(ex, HERE=here, FROZEN=here / "freeze.json", INPUTS=files))
        self.key = ex.digest("ispras/0")
        kept = {self.key: record(ex.digest("site"), self.key, 36)}
        self.data = {
            "revision": ex.REVISION,
            "source": ex.SOURCE,
            "prior": ex.PRIOR,
            "protocol": ex.digest("plan"),
            "audit": ex.digest("selection"),
            "columns": ex.COLUMNS,
            "retained": kept,
            "excluded": {ex.digest(f"ispras/{i}"): ["old"] for i in range(1, ex.COUNT)},
            "commitment": ex.commitment(kept),
            "order": ex.commitment(list(kept)),
        }
        self.manifest = here / "manifest.json"
        self.manifest.write_text(json.dumps(self.data))
        self.report = str(self.root / "report.json")

    def test_membership(self):
        self.assertEqual(ex.select(), self.data)
        self.manifest.write_text('{"key":1,"key":2}')
        with self.assertRaisesRegex(ValueError, "duplicate"):
            ex.select()
        for field, value in (
            ("revision", "changed"),
            ("source", ex.digest("changed")),
            ("prior", {"earlier": 13_884}),
            ("protocol", ex.digest("changed")),
            ("excluded", {}),
            ("excluded", {**self.data["excluded"], self.key: ["overlap"]}),
            ("commitment", ex.digest("changed")),
            ("order", ex.digest("changed")),
        ):
            self.manifest.write_text(json.dumps({**self.data, field: value}))
            with self.subTest(field=field), self.assertRaises(ValueError):
                ex.select()
        for column, value, error in ((5, 35, "size"), (6, True, "size"), (2, ex.digest("changed"), "raw HTML")):
            row = self.data["retained"][self.key]
            original, row[column] = row[column], value
            self.data["commitment"] = ex.commitment(self.data["retained"])
            self.manifest.write_text(json.dumps(self.data))
            with self.assertRaisesRegex(ValueError, error):
                ex.select()
            row[column] = original

    def cli(self, *args):
        with patch.object(sys, "argv", ["compare.py", *args]), patch("builtins.print"):
            ex.main()

    def fake_releases(self):
        for number in ex.RELEASES.values():
            folder = self.root / number
            folder.mkdir()
            body = b"\x7fELF\x02\x01" + bytes(12) + b"\x3e\x00" + number.encode()
            path = folder / f"blood-spider-{number}-linux-x86_64.tar.gz"
            with tarfile.open(path, "w:gz") as archive:
                item = tarfile.TarInfo("spider")
                item.size = len(body)
                archive.addfile(item, io.BytesIO(body))
            (folder / "SHA256SUMS.txt").write_text(f"{ex.digest(path.read_bytes())}  {path.name}\n")

        def version(cmd, **_):
            return "spider " + cmd[0].read_bytes()[20:].decode()

        self.enterContext(patch.object(ex, "version", side_effect=ex.protocol(self.data)["packages"].get))
        self.enterContext(patch.object(ex.platform, "python_version", return_value="3.12.14"))
        self.enterContext(patch.object(ex.platform, "machine", return_value="x86_64"))
        self.enterContext(patch.object(ex.platform, "python_implementation", return_value="CPython"))
        self.enterContext(patch.object(sys, "platform", "linux"))
        return self.enterContext(patch.object(subprocess, "check_output", side_effect=version))

    def test_commit_guard(self):
        plan = ex.protocol(self.data)
        ex.FROZEN.write_bytes(b"freeze")

        def head(cmd, cwd):
            self.assertEqual(cmd[:3], ["git", "--no-replace-objects", "show"])
            return (cwd / cmd[3].removeprefix("HEAD:./")).read_bytes()

        with patch.object(subprocess, "check_output", side_effect=head) as git:
            ex.committed(plan, b"freeze")
            self.assertEqual(git.call_count, len(ex.INPUTS) + 1)
            self.manifest.write_text("changed")
            with self.assertRaisesRegex(ValueError, "commit protocol"):
                ex.committed(plan, b"freeze")

    def test_freeze_and_drift(self):
        cli = self.fake_releases()
        self.cli("--select")
        self.cli("--freeze", "--releases", str(self.root))
        self.assertEqual(cli.call_count, 2)
        with self.assertRaisesRegex(ValueError, "exists"):
            self.cli("--freeze", "--releases", str(self.root))
        plan = ex.protocol(self.data)
        self.assertEqual(plan["releases"], {"candidate": "0.39.0", "previous": "0.38.0"})
        self.assertEqual(plan["timeout_seconds"], 30)
        self.cli("--check-freeze")
        with self.assertRaisesRegex(ValueError, "drift"):
            ex.check_freeze({**plan, "seed": 1})
        frozen = ex.load(ex.FROZEN.read_bytes())
        frozen["sha256"]["previous"] = frozen["sha256"]["candidate"]
        ex.FROZEN.write_text(json.dumps(frozen))
        with self.assertRaisesRegex(ValueError, "same"):
            self.cli("--check-freeze")

    def test_bad_release_inputs(self):
        cli = self.fake_releases()
        cli.side_effect = None
        cli.return_value = "spider 0.0.0"
        with self.assertRaisesRegex(ValueError, "version"):
            self.cli("--freeze", "--releases", str(self.root))
        sums = self.root / "0.39.0/SHA256SUMS.txt"
        sums.write_bytes(sums.read_bytes() * 2)
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.cli("--freeze", "--releases", str(self.root))
        self.assertFalse(ex.FROZEN.exists())

    def test_measure_verify_and_replay(self):
        self.fake_releases()
        self.cli("--freeze", "--releases", str(self.root))
        self.enterContext(patch.object(ex, "committed"))
        self.enterContext(patch.object(ex, "engine", return_value=None))
        self.enterContext(patch.dict(sys.modules, trafilatura=SimpleNamespace(extract=None)))
        screen = SimpleNamespace(inputs=lambda path, data: [(self.key, "<p>А</p>", ["а"] * 36)])
        self.enterContext(patch.object(ispras, "screen", screen, create=True))
        calls = []

        def observe(name, paths, extract, path, words, md):
            calls.append((name, path.read_bytes()))
            return failure("empty")

        mock = self.enterContext(patch.object(ex, "observe", side_effect=observe))
        args = (self.report, "--source", "source", "--releases", str(self.root))
        self.cli("--measure", *args)
        self.assertEqual(calls, [(name, "<p>А</p>".encode()) for name in ex.READERS])
        with self.assertRaisesRegex(ValueError, "new output"):
            self.cli("--measure", *args)
        self.cli("--verify", self.report)
        self.assertEqual(len(calls), 5)
        self.cli("--replay", *args)
        self.assertEqual(len(calls), 10)
        mock.side_effect = None
        mock.return_value = failure("error")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli("--replay", *args)


if __name__ == "__main__":
    unittest.main()
