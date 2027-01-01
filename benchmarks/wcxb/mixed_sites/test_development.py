"""Synthetic mixed-site development checks without a corpus, executable or packages."""

import io
import sys
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from wcxb.mixed_sites import development as dev

c = dev.c
TEXT = "one two three four"


class Development(unittest.TestCase):
    def setUp(self):
        self.keys = ["a", "b", "c", "d", "e"]
        self.refs = {k: TEXT.split() for k in self.keys}
        self.cohort = {k: [site, c.digest(k), "", "", "", 4, kind, 1]
                       for k, site, kind in zip(self.keys, "xxyzz", ("doc", "doc", "forum", "shop", "shop"))}
        exact = c.counts(TEXT.split(), TEXT, "ok")
        empty = c.counts([], "", "empty")
        error = c.counts([], "", "error")
        self.prior = dict(spider=dict(a=exact, b=exact, c=error, d=empty, e=exact),
                          trafilatura=dict.fromkeys(self.keys, exact))
        self.replies = []
        for i, (order, pair) in enumerate(c.schedule(self.keys)):
            for name in pair:
                outputs = dict.fromkeys(order, ("ok", TEXT))
                if name == "spider":
                    outputs.update(a=("error", ""), b=("empty", ""))
                self.replies.append((100 if name == "spider" else 300, i*10 if i else 999, outputs))

    def observe(self):
        workers = dict(spider=SimpleNamespace(), trafilatura=SimpleNamespace())
        with redirect_stderr(io.StringIO()), patch.object(c, "run_pass", side_effect=self.replies):
            changes, passes = dev.observe(workers, dict.fromkeys(self.keys), self.refs, self.prior, None)
        self.assertEqual((workers["spider"].expected_exit, workers["trafilatura"].expected_exit), (1, 0))
        return dict(identity=dev.identity(c.digest("new")), platform="Linux-test", cpus=[1],
                    changes=changes, passes=passes)

    def test_scores_and_paired_costs(self):
        report = self.observe()
        summary = dev.summarize(report, self.cohort, self.prior)
        self.assertEqual(dev.verify(dict(report, summary=summary), self.cohort, self.prior), summary)
        spider = summary["readers"]["spider"]
        self.assertEqual(spider["statuses"], dict(ok=3, empty=1, error=1))
        self.assertEqual(spider["zero_tokens"], 2)
        self.assertEqual(summary["readers"]["trafilatura"]["statuses"], dict(ok=5, empty=0, error=0))
        for metric in ("word", "four"):
            self.assertEqual(spider[metric], dict(site_f1=2/3, page_f1=3/5))
            self.assertEqual(summary["vs_spider_066"][metric],
                             dict(baseline_site_f1=0.5, baseline_page_f1=3/5, site_difference=1/6,
                                  page_difference=0, wins=2, losses=2, ties=1))
            self.assertEqual(summary["by_page_type"]["doc"]["vs_spider_066"][metric]["losses"], 2)
            self.assertEqual(summary["page_changes"]["c"][metric], 1)
            self.assertEqual(summary["page_changes"]["b"][metric], -1)
        self.assertEqual(set(summary["page_changes"]), set("abcd"))
        self.assertEqual(summary["page_changes"]["c"]["previous_status"], "error")
        self.assertEqual(summary["page_changes"]["a"]["status"], "error")
        costs = summary["timing"]
        self.assertEqual(costs["readers"]["spider"]["median_retained_pss_kib"], 25)
        self.assertEqual(costs["median_paired_trafilatura_ns_over_spider_ns"], 3)
        self.assertEqual(costs["spider_faster_rounds"], 4)

    def test_peer_must_match_archive_including_counts(self):
        self.prior["trafilatura"]["a"] = c.counts([], TEXT, "ok")
        with self.assertRaisesRegex(ValueError, "Trafilatura reference drift"):
            self.observe()

    def test_reject_last_round_drift_even_when_scores_unchanged(self):
        for index, output in ((-1, ("empty", "")), (-2, ("ok", TEXT.upper()))):
            with self.subTest(index=index):
                outputs = self.replies[index][2]
                original = outputs["a"]
                outputs["a"] = output
                with self.assertRaisesRegex(ValueError, "output drift"):
                    self.observe()
                outputs["a"] = original

    def test_verify_checks_provenance_changes_and_every_pass(self):
        report = self.observe()
        report["summary"] = dev.summarize(report, self.cohort, self.prior)
        for field in report["identity"]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                modified = deepcopy(report)
                modified["identity"][field] = c.digest("different")
                dev.verify(modified, self.cohort, self.prior)
        for i in range(5):
            for j in range(2):
                with self.subTest(i=i, j=j), self.assertRaises(ValueError):
                    modified = deepcopy(report)
                    modified["passes"][i][j][3] = c.digest("different")
                    dev.verify(modified, self.cohort, self.prior)
        for edit in (lambda d: d["passes"].pop(),
                     lambda d: d["passes"][2][0].__setitem__(1, 400),
                     lambda d: d["changes"].pop("a"),
                     lambda d: d["changes"].update(e=self.prior["spider"]["e"]),
                     lambda d: d["changes"].update(f=self.prior["spider"]["e"]),
                     lambda d: d["changes"]["c"].__setitem__(0, 5),
                     lambda d: d["summary"]["page_changes"].pop("c")):
            modified = deepcopy(report)
            edit(modified)
            with self.assertRaises(ValueError):
                dev.verify(modified, self.cohort, self.prior)

    def test_same_output_cannot_change_counts(self):
        report = self.observe()
        report["changes"]["e"] = [5, 4, 1, "ok", c.digest(TEXT)]
        with self.assertRaisesRegex(ValueError, "counts changed"):
            dev.summarize(report, self.cohort, self.prior)


if __name__ == "__main__":
    unittest.main()
