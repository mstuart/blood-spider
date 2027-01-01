"""Offline synthetic checks for the mixed-page warm worker protocol."""

import io
import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import efficiency as bench


class Efficiency(unittest.TestCase):
    def setUp(self):
        self.keys = ["a", "b", "c"]
        self.cohort = {k: [k, "", bench.digest(k)] for k in self.keys}
        self.expected = {r: {k: ["ok", bench.digest(k)] for k in self.keys} for r in bench.READERS}
        changes = {"b": ["empty", bench.digest("")]}
        values = {"spider": self.expected["spider"] | changes, "trafilatura": self.expected["trafilatura"]}
        rows = []
        for i, (keys, pair) in enumerate(bench.schedule(self.keys)):
            step = []
            for reader in pair:
                ns = 100 if reader == "spider" else 300
                step.append([reader, ns if i else None, 10 * i if i else 999,
                             bench.commitment(keys, values[reader])])
            rows.append(step)
        self.report = dict(platform="Linux-test", version="spider 1.2.3", binary_sha256=bench.digest("bin"),
                           mode="--main", spider_changes=changes, passes=rows)

    def summary(self, report, focus=False):
        plan = {"packages": {}, "python": "3.12.14"}
        return bench.summarize(report, self.keys, self.cohort, self.expected, {}, plan, focus)

    def test_sample_only_depends_on_ids(self):
        ids = [bench.digest(str(i)) for i in range(200)]
        keys = bench.sample(ids)
        self.assertEqual(len(set(keys)), 128)
        self.assertEqual(keys, bench.sample(dict.fromkeys(reversed(ids))))
        schedule = list(bench.schedule(keys))
        self.assertEqual(schedule[0][0], keys)
        self.assertEqual([r[0] for _, r in schedule[1:]], ["spider", "trafilatura"] * 2)
        for order, _ in schedule:
            self.assertEqual(set(order), set(keys))
        with self.assertRaises(ValueError):
            bench.sample(self.keys)

    def test_frames_are_scrubbed_pinned_and_bounded(self):
        pages = [("x", {}), ("a", {"html": "a"})]
        mock = SimpleNamespace(pages=lambda _: pages, scrub=str, parse=str)
        with patch.dict(sys.modules, screen=mock):
            self.assertEqual(bench.frames(None, self.cohort, ["a"]), {"a": b'"a"\n'})
            with self.assertRaisesRegex(ValueError, "missing"):
                bench.frames(None, self.cohort, self.keys)
            with patch.object(bench, "FRAME", 2), self.assertRaisesRegex(ValueError, "limit"):
                bench.frames(None, self.cohort, ["a"])
            pages[1][1]["html"] = "changed"
            with self.assertRaisesRegex(ValueError, "drift"):
                bench.frames(None, self.cohort, ["a"])

    def test_reply_contract(self):
        self.assertEqual(bench.stamp(b'{"ok":false,"markdown":""}\n'), ["empty", bench.digest("")])
        for raw in [b'{"ok":true,"markdown":"abc"}', b'{"ok":false,"error":"limit"}\n',
                    b'{"ok":true,"markdown":""}\n', b'{"ok":true,"ok":true,"markdown":"a"}\n',
                    b'{"ok":1,"markdown":"a"}\n']:
            with self.assertRaises(ValueError):
                bench.stamp(raw)

    def test_worker_exchange_keeps_one_order_and_samples_after_replies(self):
        raw = b"".join(json.dumps(dict(ok=True, markdown=k)).encode() + b"\n" for k in self.keys)
        worker = SimpleNamespace(stdin=io.BytesIO(), stdout=io.BytesIO(raw), pid=123)
        requests = {k: k.encode() + b"\n" for k in self.keys}

        def retained(pid):
            self.assertEqual(pid, 123)
            self.assertEqual(worker.stdout.tell(), len(raw))
            return 200

        with (patch.object(bench, "pss", side_effect=retained), patch.object(bench.signal, "alarm"),
              patch.object(bench, "perf_counter_ns", side_effect=[1, 4, 9, 11, 15, 16])):
            ns, kib, outputs = bench.run_pass(worker, self.keys, requests)
        self.assertEqual((ns, kib, outputs), (6, 200, self.expected["spider"]))
        self.assertEqual(worker.stdin.getvalue(), b"a\nb\nc\n")

    def test_paired_medians_exclude_warmup_and_bind_order_and_outputs(self):
        summary = self.summary(self.report)
        self.assertEqual(summary["median_paired_trafilatura_ns_over_spider_ns"], 3)
        self.assertEqual(summary["spider_faster_rounds"], 4)
        self.assertEqual(summary["readers"]["spider"]["median_retained_pss_kib"], 25)
        self.assertEqual(summary["readers"]["spider"]["empty"], 1)
        self.assertEqual(summary["spider_reference_differences"], 1)
        with self.assertRaisesRegex(ValueError, "wrong mode"):
            self.summary(self.report, True)
        for change in [lambda d: d["passes"].pop(), lambda d: d["passes"][2].reverse(),
                       lambda d: d["spider_changes"].clear(),
                       lambda d: d["passes"][0][0].__setitem__(1, 42),
                       lambda d: d["passes"][1][0].__setitem__(1, True),
                       lambda d: d["passes"][2][1].__setitem__(2, 0),
                       lambda d: d["passes"][3][0].__setitem__(3, bench.digest("other"))]:
            report = deepcopy(self.report)
            change(report)
            with self.assertRaises(ValueError):
                self.summary(report)


if __name__ == "__main__":
    unittest.main()
