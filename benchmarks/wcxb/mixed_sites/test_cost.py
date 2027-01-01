"""Synthetic matched-reader checks without a corpus, packages or executables."""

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
from wcxb.mixed_sites import cost

c = cost.c
TEXT = "one two three four"


class Cost(unittest.TestCase):
    def setUp(self):
        self.refs = {k: TEXT.split() for k in "abc"}
        self.cohort = {k: [site, c.digest(k), "", "", "", 4, "doc", 1] for k, site in zip("abc", "xxy")}
        self.identity = dict(binary_sha256=c.digest("candidate"), rounds=4)
        self.outputs = dict(spider=dict(a=("ok", TEXT), b=("empty", ""), c=("error", "")),
                            trafilatura=dict(a=("empty", ""), b=("ok", TEXT), c=("ok", TEXT)))
        self.rows = {name: {k: c.counts(self.refs[k], text, status) for k, (status, text) in values.items()}
                     for name, values in self.outputs.items()}

    def report(self, drift=None):
        workers = {name: SimpleNamespace() for name in c.READERS}
        replies = []
        for i, (order, pair) in enumerate(c.schedule(sorted(self.refs))):
            for name in pair:
                out = {k: self.outputs[name][k] for k in order}
                if drift and drift[0] == name and drift[1] in (i, "all"):
                    out[drift[2]] = drift[3]
                replies.append((100 if name == "spider" else 300, i*10 if i else 999, out))
        with redirect_stderr(io.StringIO()), patch.object(c, "run_pass", side_effect=replies):
            passes = cost.observe(workers, dict.fromkeys(self.refs), self.refs, self.rows, None)
        self.assertEqual((workers["spider"].expected_exit, workers["trafilatura"].expected_exit), (1, 0))
        return dict(identity=self.identity, platform="Linux-test", cpus=[1], passes=passes)

    def test_exact_archive_and_stability_for_both_workers(self):
        for name, ok, empty in (("spider", "a", "b"), ("trafilatura", "b", "a")):
            for i in ("all", 0, 4):
                for key, reply in ((ok, ("ok", TEXT.upper())), (empty, ("error", ""))):
                    with self.subTest(name=name, i=i, key=key), self.assertRaises(ValueError):
                        self.report((name, i, key, reply))

    def test_scores_costs_and_build_pin(self):
        report = self.report()
        summary = cost.summarize(report, self.identity, self.cohort, self.rows)
        spider, peer = (summary["readers"][name] for name in c.READERS)
        self.assertEqual(spider["statuses"], dict(ok=1, empty=1, error=1))
        self.assertEqual(peer["statuses"], dict(ok=2, empty=1, error=0))
        for metric in ("word", "four"):
            self.assertEqual(spider[metric], dict(site_f1=0.25, page_f1=1/3))
            self.assertEqual(peer[metric], dict(site_f1=0.75, page_f1=2/3))
        timing = summary["timing"]
        self.assertEqual(timing["readers"]["spider"]["median_retained_pss_kib"], 25)
        self.assertEqual(timing["median_paired_trafilatura_ns_over_spider_ns"], 3)
        self.assertEqual(timing["spider_faster_rounds"], 4)
        saved = dict(report, summary=summary)
        argv = ["cost.py", "--verify", "test.json", "--after-sha256", self.identity["binary_sha256"]]
        archive = (dict(retained=self.cohort), self.identity, self.rows)
        with (patch.object(sys, "argv", argv), patch.object(c, "read", return_value=saved),
              patch.object(cost, "archive", return_value=archive), redirect_stdout(io.StringIO()) as out):
            cost.main()
            self.assertEqual(json.loads(out.getvalue()), summary)
            argv[-1] = c.digest("wrong")
            with self.assertRaisesRegex(ValueError, "unexpected 0.68"):
                cost.main()

    def test_verify_checks_warmup_timed_pairs_and_summary(self):
        report = self.report()
        saved = dict(report, summary=cost.summarize(report, self.identity, self.cohort, self.rows))
        for edit in (lambda d: d["identity"].update(rounds=5),
                     lambda d: d["passes"][0][0].__setitem__(3, c.digest("wrong")),
                     lambda d: d["passes"][-1][1].__setitem__(3, c.digest("wrong")),
                     lambda d: d["passes"][1].reverse(),
                     lambda d: d["passes"].pop(),
                     lambda d: d["passes"][2][0].__setitem__(1, 400),
                     lambda d: d["summary"]["readers"]["spider"]["statuses"].update(error=0)):
            changed = deepcopy(saved)
            edit(changed)
            with self.assertRaises(ValueError):
                cost.verify(changed, self.identity, self.cohort, self.rows)


if __name__ == "__main__":
    unittest.main()
