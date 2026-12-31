"""Synthetic publisher comparison checks. No corpus, releases or installed readers needed."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publishers
from publishers import compare as ex


def record(site, key, count=4):
    raw = ex.digest(key)
    return [site, raw, raw, ex.digest(key + "text"), ex.digest(key + "words"), count]


class Statistics(unittest.TestCase):
    def setUp(self):
        self.cohort = {k: record(site, k) for k, site in (("x", "b"), ("y", "b"), ("z", "a"))}
        self.rows = {}
        for key in self.cohort:
            exact = [4, 4, 1, "ok", ex.digest("one two three four")]
            empty = [0, 0, 0, "empty", ex.digest("")]
            self.rows[key] = {
                "candidate": exact if key != "z" else empty,
                "previous": [4, 4, 0, "ok", ex.digest("four three two one")],
                "trafilatura": exact if key == "z" else empty,
            }

    def test_paired_site_means(self):
        report = ex.report(self.rows, self.cohort, b"freeze")
        scores = report["summary"]
        candidate = scores["readers"]["candidate"]
        self.assertEqual(candidate["page_f1"], 2 / 3)
        self.assertEqual(candidate["site_f1"], 0.5)
        self.assertEqual(candidate["site_four"], 0.5)
        self.assertEqual(candidate["statuses"], dict(ok=2, empty=1, timeout=0, error=0))
        self.assertEqual(candidate["zero_tokens"], 1)
        primary = scores["paired"]["candidate_minus_trafilatura"]
        self.assertEqual(primary["site_difference"], 0)
        self.assertEqual(primary["page_difference"], 1 / 3)
        self.assertEqual(primary["paired95"], [-1, 1])
        secondary = scores["paired"]["candidate_minus_previous"]
        self.assertEqual(secondary["site_difference"], -0.5)
        self.assertEqual(secondary["four"]["site_difference"], 0.5)
        self.assertEqual(secondary["tied"], 2)
        reverse = ex.report(dict(reversed(self.rows.items())), self.cohort, b"freeze")
        self.assertEqual(reverse["summary"], scores)
        self.assertNotEqual(reverse["order_sha256"], report["order_sha256"])

    def test_sorted_site_resampling_and_ranks(self):
        values = {f"{i:02}": (i - 12) ** 3 for i in reversed(range(23))}
        cohort = {k: record(k, k) for k in values}
        scores = {"candidate": values, "previous": dict.fromkeys(values, 0)}
        self.assertEqual(ex.contrast(scores, "previous", cohort)["paired95"], [-8881 / 23, 2446 / 23])
        self.assertEqual(ex.interval([-1.0]), [-1, -1])

    def test_report_integrity(self):
        report = ex.report(self.rows, self.cohort, b"freeze")
        ex.verify(report, self.cohort, b"freeze")
        with self.assertRaisesRegex(ValueError, "drift"):
            ex.verify(report, self.cohort, b"different")
        changed = json.loads(json.dumps(report))
        changed["summary"]["readers"]["candidate"]["statuses"]["timeout"] = False
        with self.assertRaisesRegex(ValueError, "drift"):
            ex.verify(changed, self.cohort, b"freeze")
        report["rows"]["x"]["candidate"][4] = ex.digest("changed")
        with self.assertRaisesRegex(ValueError, "drift"):
            ex.verify(report, self.cohort, b"freeze")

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
            [0, 0, 0, "dropped", ex.digest("")],
            [4, 4, 1, "ok", "bad"],
        ):
            self.rows["x"]["candidate"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                ex.summarize(self.rows, self.cohort)


class Workflow(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        here = root / "publishers"
        here.mkdir()
        (root / "articles").mkdir()
        (root / "articles/requirements.txt").write_text("trafilatura==2.4.0\n")
        (here / "PROTOCOL.md").write_text("plan")
        (here / "screen.py").write_text("selection")
        files = ("manifest.json", "PROTOCOL.md", "screen.py", "../articles/requirements.txt")
        self.enterContext(patch.multiple(ex, HERE=here, FROZEN=here / "freeze.json", INPUTS=files))
        self.key = ex.digest("page")
        kept = {self.key: record(ex.digest("site"), self.key, 36)}
        self.data = {
            "revision": ex.REVISION,
            "source": ex.SOURCE,
            "prior": ex.PRIOR,
            "protocol": ex.digest("plan"),
            "audit": ex.digest("selection"),
            "retained": kept,
            "excluded": {ex.digest(str(i)): ["old"] for i in range(423)},
            "commitment": ex.commitment(kept),
        }
        self.manifest = here / "manifest.json"
        self.manifest.write_text(json.dumps(self.data))
        self.report = str(root / "report.json")

    def test_membership(self):
        self.assertEqual(ex.select(), self.data)
        self.manifest.write_text('{"key":1,"key":2}')
        with self.assertRaisesRegex(ValueError, "duplicate"):
            ex.select()
        for field, value in (
            ("revision", "changed"),
            ("source", ex.digest("changed")),
            ("prior", {"earlier": 13_883}),
            ("protocol", ex.digest("changed")),
            ("excluded", {}),
            ("excluded", {**self.data["excluded"], self.key: ["overlap"]}),
            ("commitment", ex.digest("changed")),
        ):
            self.manifest.write_text(json.dumps({**self.data, field: value}))
            with self.subTest(field=field), self.assertRaises(ValueError):
                ex.select()
        for column, value, error in ((5, 35, "size"), (2, ex.digest("changed"), "raw HTML")):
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
        def release(folder, number):
            body = number.encode()
            return body, {name: ex.digest(body) for name in ("binary", "archive", "checksums")}

        self.enterContext(patch.object(ex.regions.base, "release", side_effect=release))
        self.enterContext(patch.object(ex, "version", side_effect=ex.protocol(self.data)["packages"].get))
        self.enterContext(patch.object(ex.platform, "python_version", return_value="3.12.14"))
        self.enterContext(patch.object(ex.platform, "machine", return_value="x86_64"))
        self.enterContext(patch.object(ex.platform, "python_implementation", return_value="CPython"))
        self.enterContext(patch.object(sys, "platform", "linux"))
        return self.enterContext(
            patch.object(subprocess, "check_output", side_effect=lambda cmd, **_: "spider " + cmd[0].read_text())
        )

    def test_commit_guard(self):
        plan = ex.protocol(self.data)
        ex.FROZEN.write_bytes(b"freeze")

        def head(cmd, cwd):
            self.assertEqual(cmd[:3], ["git", "--no-replace-objects", "show"])
            self.assertTrue(cmd[3].startswith("HEAD:./"))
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
        self.cli("--freeze", "--releases", ".")
        self.assertEqual(cli.call_count, 2)
        with self.assertRaisesRegex(ValueError, "exists"):
            self.cli("--freeze", "--releases", ".")
        plan = ex.protocol(self.data)
        self.assertEqual(plan["releases"], {"candidate": "0.37.0", "previous": "0.36.0"})
        self.assertEqual(plan["command"], ["markdown", "FILE", "--main", "--large-file"])
        self.assertEqual(plan["timeout_seconds"], 30)
        self.cli("--check-freeze")
        with self.assertRaisesRegex(ValueError, "drift"):
            ex.check_freeze({**plan, "seed": 1})
        frozen = json.loads(ex.FROZEN.read_bytes())
        frozen["sha256"]["previous"] = frozen["sha256"]["candidate"]
        ex.FROZEN.write_text(json.dumps(frozen))
        with self.assertRaisesRegex(ValueError, "same"):
            self.cli("--check-freeze")

    def test_measure_verify_and_replay(self):
        self.fake_releases()
        self.cli("--freeze", "--releases", ".")
        self.enterContext(patch.object(ex, "committed"))
        self.enterContext(patch.object(ex, "engine", return_value=None))
        self.enterContext(patch.dict(sys.modules, trafilatura=SimpleNamespace(extract=None)))
        screen = SimpleNamespace(inputs=lambda path, data: [(self.key, "<p>Café</p>", ["café"] * 36)])
        self.enterContext(patch.object(publishers, "screen", screen, create=True))
        calls = []

        def observe(name, paths, extract, path, words, md):
            calls.append((name, path.read_bytes()))
            status = dict(candidate="timeout", previous="error", trafilatura="empty")[name]
            return [0, 0, 0, status, ex.digest("")]

        mock = self.enterContext(patch.object(ex.regions, "observe", side_effect=observe))
        args = (self.report, "--source", "source", "--releases", ".")
        self.cli("--measure", *args)
        self.assertEqual(calls, [(name, "<p>Café</p>".encode()) for name in ex.READERS])
        with self.assertRaisesRegex(ValueError, "new output"):
            self.cli("--measure", *args)
        self.cli("--verify", self.report)
        self.assertEqual(len(calls), 3)
        self.cli("--replay", *args)
        self.assertEqual(len(calls), 6)
        mock.side_effect = None
        mock.return_value = [0, 0, 0, "ok", ex.digest("---")]
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli("--replay", *args)


if __name__ == "__main__":
    unittest.main()
