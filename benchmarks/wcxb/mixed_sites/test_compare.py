"""Synthetic offline checks. No readers or page archives needed."""

import io
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare as c


class Comparison(unittest.TestCase):
    def setUp(self):
        self.keys = ["a", "b", "c"]
        self.cohort = {k: [site, c.digest(k), "", "", "", 4, kind, 1]
                       for k, site, kind in zip(self.keys, "xxy", ("doc", "doc", "forum"))}
        exact = c.counts("one two three four".split(), "one two three four", "ok")
        empty, error = (c.counts([], "", s) for s in ("empty", "error"))
        rows = dict(spider=dict(a=exact, b=exact, c=error), trafilatura=dict(a=empty, b=empty, c=exact))
        passes = []
        for i, (order, pair) in enumerate(c.schedule(self.keys)):
            records = []
            for name in pair:
                ns = 100 if name == "spider" else 300
                sha = c.commitment(order, {k: row[3:] for k, row in rows[name].items()})
                records.append([name, ns if i else None, 10*i if i else 999, sha])
            passes.append(records)
        self.report = dict(platform="Linux-test", cpus=[1], rows=rows, passes=passes, freeze_sha256="freeze")

    def test_equal_site_and_page_scores_keep_empty_and_errors(self):
        result = c.summarize(self.report, self.cohort, "freeze")
        self.assertEqual(result["sites"], 2)
        for metric in ("word", "four"):
            self.assertEqual(result["readers"]["spider"][metric], dict(site_f1=0.5, page_f1=2/3))
        self.assertEqual(result["readers"]["spider"]["statuses"], dict(ok=2, empty=0, error=1))
        self.assertEqual(result["readers"]["trafilatura"]["statuses"]["empty"], 2)
        self.assertEqual(result["word"], dict(wins=2, losses=1, ties=0, site_difference=0,
                                              page_difference=1/3, site_interval_95=[-1, 1]))
        self.assertEqual(result["by_page_type"]["forum"]["word"]["losses"], 1)
        self.assertEqual(result["timing"]["readers"]["spider"]["median_retained_pss_kib"], 25)
        self.assertEqual(result["timing"]["median_paired_trafilatura_ns_over_spider_ns"], 3)
        self.assertEqual(result["timing"]["spider_faster_rounds"], 4)

    def test_exact_tie(self):
        rows = self.report["rows"]
        rows["spider"]["a"] = [2, 1, 0, "ok", c.digest("one x")]
        rows["trafilatura"]["a"] = [8, 2, 0, "ok", c.digest("one two x x x x x x")]
        self.assertEqual(c.scores(rows, self.cohort, ["a"])["word"]["ties"], 1)

    def test_reject_invalid_passes_scores_and_freeze(self):
        for change in (lambda d: d["passes"].pop(), lambda d: d["passes"][2].reverse(),
                       lambda d: d["passes"][1][0].__setitem__(3, "changed"),
                       lambda d: d["passes"][2][0].__setitem__(1, True),
                       lambda d: d["passes"][0][0].__setitem__(1, 1),
                       lambda d: d["passes"][3][1].__setitem__(2, 0),
                       lambda d: d["rows"]["spider"].pop("a"),
                       lambda d: d["rows"]["spider"]["a"].__setitem__(1, 5),
                       lambda d: d["rows"]["spider"]["c"].__setitem__(0, 1),
                       lambda d: d.update(freeze_sha256="changed")):
            data = deepcopy(self.report)
            change(data)
            with self.assertRaises(ValueError):
                c.summarize(data, self.cohort, "freeze")

    def test_frames(self):
        pages = [(k, k, ["x"]*4) for k in self.keys]
        requests, _ = c.frames(pages, self.cohort)
        self.assertEqual(requests["a"], b'"a"\n')
        for bad in (pages[:-1], pages*2, [("a", "changed", ["x"]*4)]):
            with self.assertRaises(ValueError):
                c.frames(bad, self.cohort)
        with patch.object(c, "FRAME", 2), self.assertRaises(ValueError):
            c.frames(pages, self.cohort)

    def test_reply_contract_and_elapsed_time(self):
        replies = (b'{"ok":true,"markdown":"ok"}\n{"ok":false,"markdown":""}\n'
                   b'{"ok":false,"error":"unsupported"}\n')
        proc = SimpleNamespace(stdin=io.BytesIO(), stdout=io.BytesIO(replies), pid=1)
        with (patch.object(c.eff, "pss", return_value=23), patch.object(c.signal, "alarm"),
              patch.object(c, "perf_counter_ns", side_effect=[0, 1, 5, 7, 9, 12])):
            result = c.run_pass(proc, self.keys, dict.fromkeys(self.keys, b'"a"\n'))
        self.assertEqual(result, (6, 23, dict(a=("ok", "ok"), b=("empty", ""), c=("error", ""))))
        for raw in (b"", b'{"ok":false,"markdown":"x"}\n', b'{"ok":true,"markdown":""}\n',
                    b'{"ok":false,"ok":false,"error":"bad"}\n', b'{"ok":true,"markdown":"x"}'):
            with self.assertRaises(ValueError):
                c.decode(raw)


if __name__ == "__main__":
    unittest.main()
