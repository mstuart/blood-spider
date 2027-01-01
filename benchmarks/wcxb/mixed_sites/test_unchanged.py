"""Offline checks for unchanged 0.67 outputs and paired 0.68 measurements."""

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
from wcxb.mixed_sites import unchanged as u


class Unchanged(unittest.TestCase):
    def setUp(self):
        self.outputs = {"a": ("empty", ""), "b": ("ok", "saved Markdown")}
        self.expected = {k: [s, u.digest(text)] for k, (s, text) in self.outputs.items()}
        self.identity = dict(binary_sha256=[u.digest("old"), u.digest("new")], rounds=12)

    def test_archive_uses_only_067_and_allows_distinct_candidates(self):
        data, original, rows = u.pair.archive()
        reference = deepcopy(original)
        with patch.object(u.pair, "archive", return_value=(data, original, rows)):
            for sha in (u.digest("first"), u.digest("second")):
                _, identity, expected = u.archive(sha)
                self.assertEqual(identity["versions"], ["spider 0.67.0", "spider 0.68.0"])
                self.assertEqual(identity["binary_sha256"], [original["binary_sha256"][1], sha])
                self.assertEqual(len(expected), 253)
                self.assertEqual(expected, rows["0.67"])
                self.assertNotEqual(expected, rows["0.66"])
            self.assertEqual(original, reference)
            for sha in ("", "abc", *original["binary_sha256"]):
                with self.assertRaisesRegex(ValueError, "invalid 0.68"):
                    u.archive(sha)
            original["development_sha256"] = u.digest("replacement")
            with self.assertRaisesRegex(ValueError, "changed 0.67"):
                u.archive(u.digest("new"))

    def report(self, drift=None):
        workers = {name: SimpleNamespace() for name in u.READERS}
        calls = []

        def run(proc, order, requests):
            i = len(calls) // 2
            before = proc is workers["0.67"]
            calls.append((before, order))
            output = self.outputs.copy()
            if drift == (i, before):
                output["a"] = ("error", "") if before else ("ok", "new")
            # Equal median times but different median paired ratio.
            ns = (10, 20, 40) if before else (30, 10, 20)
            return (ns[(i-1)//4] * 1_000_000 if i else 999, 100 + i if i else 900, output)

        with patch.object(u.c, "run_pass", run), redirect_stderr(io.StringIO()):
            passes = u.observe(workers, dict.fromkeys(self.outputs), self.expected)
        self.assertEqual(len(calls), 26)
        self.assertEqual([w.expected_exit for w in workers.values()], [1, 1])
        for i, (order, _) in enumerate(u.pair.schedule(self.outputs)):
            first = i == 0 or i % 2 == 1
            self.assertEqual(calls[2*i:2*i+2], [(first, order), (not first, order)])
        return dict(platform="Linux-test", cpus=[0], identity=self.identity, passes=passes)

    def test_both_workers_must_match_the_archive(self):
        for i in (0, 12):
            for before in (True, False):
                with self.subTest(i=i, before=before), self.assertRaisesRegex(ValueError, "differs from 0.67"):
                    self.report((i, before))

    def test_costs_and_cli_build_pin(self):
        report = self.report()
        summary = u.summarize(report, self.identity, self.expected)
        self.assertEqual(summary["rounds"], 12)
        self.assertEqual(summary["median_paired_068_ns_over_067_ns"], 0.5)
        self.assertEqual(summary["faster_068"], 8)
        for name in ("0.67", "0.68"):
            self.assertEqual(summary["readers"][name],
                             dict(median_wall_ns=20_000_000, pages_s=100, median_retained_pss_kib=106.5))
        raw = json.dumps(dict(report, summary=summary)).encode()
        argv = ["unchanged.py", "--verify", "synthetic.json", "--after-sha256", u.digest("new")]
        with (patch.object(sys, "argv", argv), patch.object(Path, "read_bytes", return_value=raw),
              patch.object(u, "archive", return_value=(None, self.identity, self.expected)),
              redirect_stdout(io.StringIO()) as out):
            u.main()
            self.assertEqual(json.loads(out.getvalue()), summary)
            argv[-1] = u.digest("other")
            with self.assertRaisesRegex(ValueError, "unexpected 0.68"):
                u.main()

    def test_verify_checks_each_observation_and_summary(self):
        report = self.report()
        for i in range(13):
            for j in range(2):
                changed = deepcopy(report)
                changed["passes"][i][j][3] = u.digest("different")
                with self.assertRaisesRegex(ValueError, "output drift"):
                    u.summarize(changed, self.identity, self.expected)
        saved = dict(report, summary=u.summarize(report, self.identity, self.expected))
        for edit in (lambda d: d["identity"]["binary_sha256"].reverse(),
                     lambda d: d.update(cpus=[1, 2]), lambda d: d["passes"].pop(),
                     lambda d: d["passes"][2].reverse(),
                     lambda d: d["passes"][0][0].__setitem__(1, 123),
                     lambda d: d["passes"][2][1].__setitem__(1, True),
                     lambda d: d["passes"][2][0].__setitem__(2, 0),
                     lambda d: d["passes"][1][0].__setitem__(1, 123),
                     lambda d: d["summary"].update(ties=1)):
            changed = deepcopy(saved)
            edit(changed)
            with self.assertRaises(ValueError):
                u.verify(changed, self.identity, self.expected)


if __name__ == "__main__":
    unittest.main()
