"""Synthetic tests for the three-worker mixed-site protocol."""

import io
import sys
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import focus69 as f

TEXT = "one two three four"
GOLD = TEXT.split()


class Focus69(unittest.TestCase):
    def setUp(self):
        cohort = {k: [site, "", "", "", "", 4, "forum", 1] for k, site in zip("abc", "112")}
        full = f.c.counts(GOLD, TEXT, "ok")
        old = dict(a=full, b=f.c.counts(GOLD, "", "empty"), c=full)
        self.prior = dict(spider=old, trafilatura=dict.fromkeys(cohort, full))
        self.sources = {k: (dict(retained=cohort), self.prior) for k in ("mixed_sites", "transfer")}
        self.info = f.identity(f.digest("candidate"))

    def group(self, drift=None):
        workers = {name: SimpleNamespace(name=name, i=0) for name in f.READERS}

        def fake(proc, order, requests):
            i, name = proc.i, proc.name
            proc.i += 1
            out = dict.fromkeys(order, ("ok", TEXT))
            if name == "before":
                out["b"] = "empty", ""
            if name == "trafilatura":
                out["c"] = "error", ""
            if drift == (name, i):
                out["a"] = "ok", TEXT.upper()
            return dict(before=10, after=5, trafilatura=80)[name], i * 10 if i else 999, out

        with redirect_stderr(io.StringIO()):
            group = f.observe(workers, dict.fromkeys("abc"), dict.fromkeys("abc", GOLD), self.prior, None, fake)
        self.assertEqual([w.expected_exit for w in workers.values()], [1, 0, 0])
        return group

    def report(self):
        return dict(identity=deepcopy(self.info), platform="Linux-test", cpu=0,
                    groups={name: self.group() for name in self.sources})

    def test_weighting_timings_and_failures(self):
        result = f.summarize(self.report(), self.info, self.sources)
        for group in result["groups"].values():
            self.assertEqual(group["changed"], dict(before=0, after=1, trafilatura=1))
            readers = group["readers"]
            self.assertEqual(readers["before"]["statuses"]["empty"], 1)
            self.assertEqual(readers["trafilatura"]["statuses"]["error"], 1)
            for metric in ("word", "four"):
                self.assertEqual(readers["before"][metric], dict(site_f1=0.75, page_f1=2/3))
                self.assertEqual(readers["after"][metric], dict(site_f1=1, page_f1=1))
                self.assertEqual(readers["trafilatura"][metric], dict(site_f1=0.5, page_f1=2/3))
                self.assertEqual(group["after_minus_before"][metric]["wins"], 1)
            self.assertEqual(group["timing"]["after"]["retained_pss_kib"], 35)
            self.assertEqual(group["timing"]["before"]["after_faster_rounds"], 6)
            self.assertEqual(group["timing"]["trafilatura"]["median_paired_ns_over_after"], 16)
        self.assertEqual(len(set(f.ORDERS)), 6)

    def test_each_worker_is_stable(self):
        for name in f.READERS:
            for i in (0, 1, 6):
                with self.subTest(name=name, i=i), self.assertRaisesRegex(ValueError, "output drift"):
                    self.group((name, i))

    def test_reject_drift(self):
        report = self.report()
        for edit in (lambda d: d["identity"]["binary_sha256"].update(before="bad"),
                     lambda d: d["identity"]["sources"].clear(),
                     lambda d: d["groups"].pop("transfer"),
                     lambda d: d["groups"]["mixed_sites"]["changes"]["before"].update(a=[1]),
                     lambda d: d["groups"]["mixed_sites"]["changes"]["after"]["b"].__setitem__(1, 5),
                     lambda d: d["groups"]["mixed_sites"]["passes"].pop(),
                     lambda d: d["groups"]["mixed_sites"]["passes"][0][1].__setitem__(1, 99),
                     lambda d: d["groups"]["mixed_sites"]["passes"][1].reverse(),
                     lambda d: d["groups"]["mixed_sites"]["passes"][2][0].__setitem__(2, 0),
                     lambda d: d["groups"]["mixed_sites"]["passes"][-1][2].__setitem__(3, f.digest("bad"))):
            changed = deepcopy(report)
            edit(changed)
            with self.assertRaises(ValueError):
                f.summarize(changed, self.info, self.sources)


class MixedIntervals(unittest.TestCase):
    def test_empty_counts_as_a_loss_and_sites_get_equal_weight(self):
        import intervals70 as intervals

        cohort = {k: [site, "", "", "", "", 4] for k, site in zip("abc", "112")}
        full = f.c.counts(GOLD, TEXT, "ok")
        empty = f.c.counts(GOLD, "", "empty")
        left = dict(a=full, b=full, c=empty)
        right = dict(a=empty, b=empty, c=full)
        result = intervals.paired(cohort, left, right, 4)
        self.assertEqual((result["wins"], result["losses"], result["ties"]), (2, 1, 0))
        self.assertEqual(result["site_difference"], 0)
        self.assertAlmostEqual(result["page_difference"], 1 / 3)
        with self.assertRaises(ValueError):
            intervals.paired(cohort, dict(a=full, b=full), right, 4)

    def test_archived_four_token_intervals(self):
        import intervals70 as intervals

        groups = intervals.baseline()
        for name, wins, losses, ties, low, high in (
            ("mixed_sites", 125, 125, 3, -0.00834787, 0.04589273),
            ("transfer", 46, 56, 0, -0.01040962, 0.06722025),
        ):
            item = groups[name]["four"]
            self.assertEqual((item["wins"], item["losses"], item["ties"]), (wins, losses, ties))
            self.assertAlmostEqual(item["site_interval_95"][0], low)
            self.assertAlmostEqual(item["site_interval_95"][1], high)


if __name__ == "__main__":
    unittest.main()
