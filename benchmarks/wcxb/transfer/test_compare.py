"""Standard-library checks with synthetic membership, replies, and timing only."""

import io
import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from wcxb.transfer import compare as c


def cohort(n):
    rows = {}
    for i in range(n):
        hashes = [c.digest(f"site{max(1, i)}")] + [c.digest(f"{i}/{x}") for x in range(4)]
        rows[f"{i:04d}"] = [*hashes, 36, "forum", 512]
    return rows


def report(rows):
    keys = sorted(rows)
    workers = {name: SimpleNamespace(reader=name) for name in c.mixed.READERS}

    def reply(worker, order, _):
        results = {}
        for key in order:
            if (worker.reader == "spider") == (int(key) < 2):
                results[key] = ("ok", "sample " * 36)
            else:
                results[key] = ("error" if worker.reader == "spider" else "empty", "")
        return 123, 456, results

    with patch.object(c.mixed, "run_pass", reply), patch.object(sys, "stderr", io.StringIO()):
        outputs, passes = c.observe(workers, dict.fromkeys(keys), dict.fromkeys(keys, ["sample"] * 36), None)
    return dict(rows=outputs, passes=passes, cpus=[1], platform="Linux-test", freeze_sha256="freeze")


class Compare(unittest.TestCase):
    def setUp(self):
        all_keys = sorted(cohort(148))
        patcher = patch.dict(c.inventory.PINS, ids=c.commitment(all_keys))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.rows = cohort(3)
        self.data = dict(
            revision=c.inventory.REV, index=c.INDEX, split="test", tree_commitments=c.inventory.PINS.copy(),
            columns=c.COLUMNS, external=c.EXTERNAL, external_records=14_928, l3s_gn1_checked=False,
            helpers=c.inventory.HELPER_PIN, files=c.inventory.audit_files(), candidates=148, sites=2,
            retained=self.rows, commitment=c.commitment(self.rows), retained_types={"forum": 3},
            candidate_types={"forum": 147, "service": 1}, excluded={k: ["short"] for k in all_keys[3:]},
            reasons={"short": 145})

    def test_membership_drift(self):
        self.assertEqual(c.manifest(self.data), self.rows)
        for corrupt in (lambda d: d.update(l3s_gn1_checked=True), lambda d: d.update(split="dev"),
                        lambda d: d["files"].update({"screen.py": "bad"}),
                        lambda d: d["excluded"].update({"9999": d["excluded"].pop("0020")}),
                        lambda d: d["retained"]["0001"].__setitem__(1, c.digest("new")),
                        lambda d: d["external"].update(test=511), lambda d: d.update(retained={}),
                        lambda d: d["retained_types"].update(forum=2)):
            data = deepcopy(self.data)
            corrupt(data)
            with self.assertRaises(ValueError):
                c.manifest(data)

    def test_statuses_and_small_sample(self):
        raw = report(self.rows)
        summary = c.summarize(raw, self.rows, "freeze", self.data["candidate_types"])
        self.assertEqual(summary["sites"], 2)
        self.assertIsNone(summary["word"]["site_interval_95"])
        self.assertEqual(summary["word"]["site_difference"], 0)
        self.assertEqual(summary["word"]["page_difference"], 1/3)
        self.assertEqual(summary["readers"]["spider"]["statuses"]["error"], 1)
        self.assertEqual(summary["readers"]["trafilatura"]["statuses"]["empty"], 2)
        self.assertEqual(set(summary["absent_page_types"]), c.TYPES - {"forum"})
        self.assertNotIn("sample", json.dumps(raw))
        with self.assertRaises(ValueError):
            c.summarize(raw, {}, "freeze", {})

    def test_interval_threshold(self):
        for n in (9, 10):
            rows = cohort(n + 1)
            summary = c.summarize(report(rows), rows, "freeze", {})
            self.assertEqual(summary["sites"], n)
            self.assertEqual(summary["word"]["site_interval_95"], None if n == 9 else [-1, -0.4])

    def test_summary_and_pass_drift(self):
        saved = report(self.rows)
        saved["summary"] = c.summarize(saved, self.rows, "freeze", {})
        self.assertEqual(c.verify(saved, self.rows, "freeze", {}), saved["summary"])
        for corrupt in (lambda d: d["summary"].update(sites=99), lambda d: d["passes"].pop(),
                        lambda d: d["passes"][1].reverse(), lambda d: d.update(cpus=[1, 2]),
                        lambda d: d["rows"]["spider"].pop("0000"), lambda d: d.update(freeze_sha256="bad")):
            data = deepcopy(saved)
            corrupt(data)
            with self.assertRaises(ValueError):
                c.verify(data, self.rows, "freeze", {})

    def test_cli(self):
        with TemporaryDirectory() as tmp, patch.object(sys, "stdout", io.StringIO()):
            src, binary, plan, out = (Path(tmp) / name for name in ("synthetic", "binary", "plan", "report"))
            src.write_text(json.dumps(self.data))
            binary.write_bytes(b"synthetic")

            def run(*args):
                with patch.object(sys, "argv", ["compare.py", "--manifest", str(src), *map(str, args)]):
                    c.main()

            original = c.mixed.BINARY
            with self.assertRaises(ValueError):
                run("--freeze", plan, "--spider", binary)
            with (patch.object(c, "BINARY", c.digest(binary.read_bytes())),
                  patch.object(c, "measure", side_effect=lambda *_: report(self.rows))):
                run("--freeze", plan, "--spider", binary)
                self.assertEqual(c.mixed.BINARY, original)
                self.assertEqual(c.mixed.read(plan)["spider"], "spider 0.67.0")
                inputs = ["--plan", plan, "--spider", binary, "--wcxb", tmp]
                run("--measure", out, *inputs)
                run("--verify", out, "--plan", plan)
                run("--replay", out, *inputs)
                src.write_text(src.read_text() + "\n")
                with self.assertRaises(ValueError):
                    run("--verify", out, "--plan", plan)


if __name__ == "__main__":
    unittest.main()
