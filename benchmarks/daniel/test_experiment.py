"""Standard library tests. Use synthetic labels and mock every reader."""

import io
import json
import sys
import tarfile
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment as exp
from experiment import counts, digest


def fake_release(root, number):
    folder = root / number
    folder.mkdir()
    body = b"\x7fELF\x02\x01" + bytes(12) + b"\x3e\x00" + number.encode()
    archive = folder / f"blood-spider-{number}-linux-x86_64.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        info = tarfile.TarInfo("spider")
        info.size = len(body)
        tar.addfile(info, io.BytesIO(body))
    sums = folder / "SHA256SUMS.txt"
    sums.write_text(f"{digest(archive.read_bytes())}  {archive.name}\n")
    return sums


class Experiment(unittest.TestCase):
    def test_synthetic_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            sums = [fake_release(folder, number) for number in exp.RELEASES.values()]
            lock = folder / "freeze.json"
            outputs = ["spider " + number for number in exp.RELEASES.values()]
            with (
                patch.object(exp, "environment"),
                patch.object(exp.subprocess, "check_output", side_effect=outputs),
                patch.object(exp, "FROZEN", lock),
            ):
                _, hashes = exp.readers(folder, folder)
                data = {"protocol": exp.protocol(), "sha256": hashes}
                self.assertEqual(data["protocol"]["packages"]["trafilatura"], "2.4.0")
                lock.write_text(json.dumps(data))
                raw, saved = exp.freeze_bytes()
                self.assertEqual((raw, saved), (lock.read_bytes(), hashes))
                with self.assertRaisesRegex(ValueError, "differs"):
                    exp.readers(folder, folder, {})
                with (
                    patch.object(exp, "SEED", 99),
                    self.assertRaisesRegex(ValueError, "protocol"),
                ):
                    exp.freeze_bytes()
                hashes["previous"]["binary"] = hashes["candidate"]["binary"]
                lock.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, "same executable"):
                    exp.freeze_bytes()
                sums[0].write_text("wrong archive")
                with self.assertRaisesRegex(ValueError, "checksum"):
                    exp.readers(folder, folder)

    def test_full_input_validation(self):
        source = "<html>Ａ &amp; B 中国</html>"
        ref = "<p>Ａ &amp; B 中国</p>"
        row = ("file", "Chinese", source, ref)
        other = ("other", "English", "", "")
        key = digest("file")
        cohort = {key: ["Chinese", "domain", digest(source), digest(ref), 4]}
        data = {"retained": cohort, "excluded": {digest("other"): ["missing"]}}
        with patch.object(exp.audit, "source", return_value=[row, other]):
            self.assertEqual(
                exp.load_pages(None, data),
                {key: (source.encode(), ["a", "b", "中", "国"])},
            )
        for changed in [
            [row],
            [other],
            [row, row, other],
            [("file", "English", source, ref), other],
            [("file", "Chinese", source + " ", ref), other],
            [("file", "Chinese", source, ref + " "), other],
        ]:
            with (
                patch.object(exp.audit, "source", return_value=changed),
                self.assertRaises(ValueError),
            ):
                exp.load_pages(None, data)

    def test_attempt_order_and_freeze(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pages = {"z": (b"last", ["last"]), "a": (b"first", ["first"])}
            cohort = {key: ["language", key, "", "", 1] for key in pages}
            visits = []

            def mock(name, paths, path, gold):
                visits.append((path.read_bytes(), name))
                return counts(gold, gold[0], "ok")

            with (
                patch.object(exp, "load_pages", return_value=pages),
                patch.object(exp, "observe", side_effect=mock),
                patch.object(exp, "freeze_bytes", return_value=(b"lock", {})),
            ):
                data = exp.measure(root, {}, None, {"retained": cohort}, b"lock", {})
                self.assertEqual(visits, [(raw, r) for raw in (b"first", b"last") for r in exp.READERS])
                exp.verify(data, cohort, b"lock")
                with self.assertRaisesRegex(ValueError, "freeze changed"):
                    exp.measure(root, {}, None, {"retained": cohort}, b"changed", {})
            with (
                patch.object(exp.subprocess, "check_output", return_value=b"other"),
                self.assertRaisesRegex(ValueError, "commit the protocol"),
            ):
                exp.committed(b"lock")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                json.loads('{"x":1,"x":2}', object_pairs_hook=exp.unique)

    def test_failure_accounting(self):
        paths = {"candidate": "mock"}
        gold = ["one", "two", "two", "four"]
        for name, result, status in [
            ("candidate", CompletedProcess([], 0, b" \n"), "empty"),
            ("candidate", CompletedProcess([], 1, b""), "empty"),
            ("candidate", CompletedProcess([], 1, b"part"), "error"),
            ("candidate", CompletedProcess([], 2, b""), "error"),
            ("candidate", CompletedProcess([], 0, b"\xff"), "error"),
            ("candidate", FileNotFoundError(), "error"),
            ("candidate", TimeoutExpired([], 30), "timeout"),
            ("trafilatura", CompletedProcess([], 1, b""), "error"),
            ("trafilatura", CompletedProcess([], 0, b""), "empty"),
            ("trafilatura", TimeoutExpired([], 30), "timeout"),
        ]:
            with patch.object(exp.subprocess, "run", side_effect=[result]) as run:
                self.assertEqual(
                    exp.observe(name, paths, "file", gold),
                    [0, 0, 0, status, digest("")],
                )
                self.assertEqual(run.call_args.kwargs["timeout"], 30)
                cmd = run.call_args.args[0]
                if name == "candidate":
                    self.assertEqual(cmd, ["mock", "article", "file", "--text", "--large-file"])
                else:
                    self.assertEqual(cmd, [sys.executable, "-I", "-B", "-c", exp.WORKER, "file"])
                    compile(exp.WORKER, "worker", "exec")
        output = "One two two four\n"
        with patch.object(exp.subprocess, "run", return_value=CompletedProcess([], 0, output.encode())):
            self.assertEqual(
                exp.observe("candidate", paths, "file", gold),
                [4, 4, 1, "ok", digest(output)],
            )

    def test_reordered_windows(self):
        # A rotation preserves every four-gram but changes the token multiplicities.
        row = counts(list("abcdabc"), "d a b c d a b", "ok")
        self.assertEqual(row[:3], [7, 6, 4])
        scores = exp.summarize({"a": dict.fromkeys(exp.READERS, row)}, {"a": ["x", "y", "", "", 7]})
        self.assertEqual(scores["readers"]["candidate"]["page_four"], 1)

    def test_site_weights_and_checks(self):
        gold = ["one", "two", "two", "four"]
        ok = counts(gold, "one two two four", "ok")
        fail = counts(gold, "", "error")
        cohort = {
            "a": ["English", "shared", "", "", 4],
            "b": ["English", "shared", "", "", 4],
            "c": ["Greek", "other", "", "", 4],
        }
        rows = {k: dict.fromkeys(exp.READERS, ok) for k in cohort}
        rows["a"]["trafilatura"] = rows["b"]["trafilatura"] = fail
        rows["c"]["candidate"] = fail
        data = exp.report(rows, cohort, b"lock")
        paired = data["summary"]["paired"]["candidate_minus_trafilatura"]
        self.assertEqual((paired["site_difference"], paired["page_difference"]), (0, 1 / 3))
        self.assertEqual(paired["paired95"], [-1, 1])
        self.assertEqual(paired["statuses"], {"error -> ok": 2, "ok -> error": 1})
        self.assertEqual((paired["better"], paired["worse"], paired["tied"]), (2, 1, 0))
        candidate = data["summary"]["readers"]["candidate"]
        self.assertEqual((candidate["page_four"], candidate["site_four"]), (2 / 3, 0.5))
        self.assertEqual(candidate["languages"]["English"]["sites"], 1)
        self.assertEqual(candidate["languages"]["Greek"]["statuses"]["error"], 1)
        exp.verify(data, cohort, b"lock")
        with self.assertRaisesRegex(ValueError, "drift"):
            exp.verify(data, cohort, b"changed")
        with self.assertRaises(ValueError):
            exp.summarize(dict(reversed(rows.items())), cohort)
        with self.assertRaises(ValueError):
            exp.summarize({"a": rows["a"]}, cohort)
        for bad in [
            [0, 0, 0, "error", digest("x")],
            [1, 0, 0, "empty", digest("")],
            [4, 5, 1, "ok", digest("x")],
            [4, 4, 2, "ok", digest("x")],
            [0, 0, 0, "ok", digest("")],
            [1, 0, 0, "skip", digest("x")],
        ]:
            changed = deepcopy(rows)
            changed["a"]["candidate"] = bad
            with self.assertRaises(ValueError):
                exp.summarize(changed, cohort)
        rows["a"]["candidate"] = fail
        with self.assertRaisesRegex(ValueError, "drift"):
            exp.verify(data, cohort, b"lock")


if __name__ == "__main__":
    unittest.main()
