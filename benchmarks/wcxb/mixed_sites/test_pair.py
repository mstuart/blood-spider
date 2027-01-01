"""Offline synthetic checks for paired timing and report verification."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from wcxb.mixed_sites import pair


class PairedCosts(unittest.TestCase):
    def setUp(self):
        self.requests = dict.fromkeys("fedcba")
        self.identity = dict(rounds=12, binary_sha256=[pair.digest("old"), pair.digest("new")])
        self.outputs = {"0.66": dict.fromkeys(self.requests, ("ok", "text")),
                        "0.67": dict.fromkeys(self.requests, ("ok", "text"))}
        self.outputs["0.66"]["a"] = ("empty", "")
        self.outputs["0.67"]["a"] = ("ok", "recovered")
        self.expected = {reader: {k: [s, pair.digest(text)] for k, (s, text) in rows.items()}
                         for reader, rows in self.outputs.items()}
        self.calls = []

    def run_pass(self, proc, order, requests):
        i = len(self.calls) // 2
        self.calls.append((proc.name, tuple(order)))
        self.assertIs(requests, self.requests)
        # Cross the readers' times so the paired median differs from the
        # ratio of medians. Outlying warmup values must have no effect.
        times = (10, 20, 40) if proc.name == "0.66" else (30, 10, 20)
        ns = times[(i-1)//4] * 1_000_000 if i else 999_000_000
        kib = (100 if proc.name == "0.66" else 200) + i if i else 999
        return ns, kib, self.outputs[proc.name]

    def report(self):
        workers = {r: SimpleNamespace(name=r) for r in pair.READERS}
        with patch.object(pair.c, "run_pass", self.run_pass), redirect_stderr(io.StringIO()):
            passes = pair.observe(workers, self.requests, self.expected)
        self.assertEqual([workers[r].expected_exit for r in pair.READERS], [1, 0])
        return dict(identity=self.identity, platform="Linux-test", cpus=[0], passes=passes)

    def saved(self):
        report = self.report()
        return dict(report, summary=pair.summarize(report, self.identity, self.expected))

    def test_orders_and_costs(self):
        saved = self.saved()
        self.assertEqual(len(self.calls), 26)
        for i in range(13):
            a, b = self.calls[2*i:2*i+2]
            self.assertEqual((a[0], b[0]), ("0.66", "0.67") if not i or i % 2 else ("0.67", "0.66"))
            self.assertEqual(a[1], b[1])
            self.assertEqual(sorted(a[1]), sorted(self.requests))
            self.assertEqual(saved["passes"][i][0][1] is None, i == 0)
        self.assertEqual(len({order for _, order in self.calls[2:]}), 12)
        summary = pair.verify(saved, self.identity, self.expected)
        self.assertEqual(summary["rounds"], 12)
        self.assertEqual(summary["pages"], 6)
        self.assertEqual(summary["median_paired_067_ns_over_066_ns"], 0.5)
        self.assertEqual(summary["paired_ratio_range"], [0.5, 3])
        self.assertEqual((summary["faster_067"], summary["ties"]), (8, 0))
        for reader, pss in (("0.66", 106.5), ("0.67", 206.5)):
            self.assertEqual(summary["readers"][reader],
                             dict(pages_s=300, median_wall_ns=20_000_000, median_retained_pss_kib=pss))

    def test_drift_on_warmup_and_last_pair(self):
        for reader, i, changed in (("0.66", 0, ("error", "")), ("0.67", 12, ("ok", "Recovered"))):
            self.calls.clear()
            original = self.run_pass

            def drift(proc, order, requests):
                ns, kib, out = original(proc, order, requests)
                if proc.name == reader and (len(self.calls)-1)//2 == i:
                    out = dict(out, a=changed)
                return ns, kib, out

            with self.subTest(reader=reader), patch.object(self, "run_pass", drift):
                with self.assertRaisesRegex(ValueError, f"output drift on pass {i}"):
                    self.report()

    def test_every_output_commitment_checked_before_summary(self):
        report = self.report()
        for i in range(13):
            for j in range(2):
                modified = deepcopy(report)
                modified["passes"][i][j][3] = pair.digest("wrong")
                with self.subTest(i=i, j=j), self.assertRaisesRegex(ValueError, "output drift"):
                    pair.summarize(modified, self.identity, self.expected)

    def test_reject_invalid_observations_or_summary(self):
        saved = self.saved()
        for edit in (lambda d: d["identity"]["binary_sha256"].reverse(),
                     lambda d: d.update(cpus=[0, 1]), lambda d: d.update(platform="Other"),
                     lambda d: d["passes"].pop(), lambda d: d["passes"][1].reverse(),
                     lambda d: d["passes"][2].pop(), lambda d: d["passes"][0][0].__setitem__(1, 42),
                     lambda d: d["passes"][1][0].__setitem__(1, True),
                     lambda d: d["passes"][1][0].__setitem__(2, 0),
                     lambda d: d["passes"][1][0].__setitem__(1, 123),
                     lambda d: d["summary"].update(ties=1)):
            modified = deepcopy(saved)
            edit(modified)
            with self.assertRaises(ValueError):
                pair.verify(modified, self.identity, self.expected)

    def test_offline_cli_and_duplicate_keys(self):
        saved = self.saved()
        raw = json.dumps(saved).encode()
        output = io.StringIO()
        with (patch.object(sys, "argv", ["pair.py", "--verify", "example.json"]),
              patch.object(pair, "archive", return_value=(None, self.identity, self.expected)),
              patch.object(Path, "read_bytes", return_value=raw) as read, redirect_stdout(output)):
            pair.main()
            self.assertEqual(json.loads(output.getvalue()), saved["summary"])
            read.return_value = b'{"summary": {}, ' + raw[1:]
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                pair.main()


if __name__ == "__main__":
    unittest.main()
