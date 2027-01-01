"""Synthetic frame trials and offline checks without binaries or a corpus."""

import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frames as f
import blood_spider


class FrameTest(unittest.TestCase):
    def setUp(self):
        rows = {str(k): {"spider": [1, 0, 0, "ok", f.digest(str(k))]} for k in range(388)}
        env = dict(python="3.12.1", spider="spider 0.69.0", large_file=True, prose=True, all_known=True,
                   binary_sha256=f.BASE, client_sha256=f.digest("client"))
        self.ref = dict(environment=env, rows=rows, frame_bytes=list(range(1, 388)) + [524288])
        self.pages = {key: (key, "") for key in rows}
        self.env = dict(python=env["python"], platform="Linux-test", cpu=0, libc="glibc 2.39",
                        versions=dict.fromkeys(f.NAMES, env["spider"]), client_sha256=env["client_sha256"],
                        binary_sha256=dict(before=f.BASE, after=f.digest("after")))

    def test_schedule_and_metrics(self):
        data = dict(environment=self.env, pairs=[])
        for i, (names, orders) in enumerate(f.schedule(self.ref)):
            self.assertEqual(names, f.NAMES if i % 2 == 0 else f.NAMES[::-1])
            self.assertEqual(orders["full"], f.p.page_order(self.pages, i + 1))
            self.assertEqual(orders["largest"] + orders["small"], [sorted(self.pages)[-1]] + sorted(self.pages)[:16])
            outputs = {s: f.p.commitment(keys, self.ref["rows"], "spider") for s, keys in orders.items()}
            pair = []
            for name in names:
                scale = 2 if name == "before" else 1
                memory = {stage: dict(rss_kib=100 * scale, pss_kib=80 * scale) for stage in f.STAGES}
                pair.append(dict(name=name, wall_ns=scale * 100000000, outputs=outputs, vmhwm_kib=240,
                                 counters=dict(worker_ticks=8 * scale, clock_hz=100), **memory))
            data["pairs"].append(pair)
        self.assertEqual(len(data["pairs"]), 8)
        data["summary"] = f.summarize(data, self.ref)
        f.verify(data, self.ref)
        metrics = data["summary"]["metrics"]
        self.assertEqual(metrics["worker_ms"]["before_median"], 160)
        self.assertEqual(metrics["wall_ns"]["paired_median_before_over_after"], 2)
        self.assertEqual(metrics["small_pss_kib"]["after_lower"], 8)
        self.assertEqual(metrics["vmhwm_kib"]["tied"], 8)
        for change in (lambda d: d["pairs"].pop(),
                       lambda d: d["pairs"][0].reverse(),
                       lambda d: d["pairs"][1][0]["outputs"].update(warmup="bad"),
                       lambda d: d["pairs"][2][1]["outputs"].update(small="bad"),
                       lambda d: d["pairs"][3][0]["counters"].update(clock_hz=1),
                       lambda d: d["pairs"][4][0]["small"].update(pss_kib=999),
                       lambda d: d["pairs"][5][1].update(vmhwm_kib=0),
                       lambda d: d["environment"]["binary_sha256"].update(after=f.BASE)):
            broken = copy.deepcopy(data)
            change(broken)
            with self.assertRaises(ValueError):
                f.summarize(broken, self.ref)
        metrics["worker_ms"]["before_median"] = 0
        with self.assertRaisesRegex(ValueError, "summary"):
            f.verify(data, self.ref)

    def test_live_output_and_probes(self):
        orders = dict(warmup=["0"], full=["1", "2"], largest=["3"], small=["4"])
        client = MagicMock()
        worker = client.prose_session.return_value.__enter__.return_value
        worker.prose_many.side_effect = lambda batch: [SimpleNamespace(ok=True, error=None, value=batch[0])]
        self.enterContext(patch.object(blood_spider, "Spider", return_value=client))
        self.enterContext(patch.object(f.os, "sched_getaffinity", return_value={0}, create=True))
        self.enterContext(patch.object(f.paired, "cpu_stat", return_value={}))
        self.enterContext(patch.object(f.paired, "worker_ticks", side_effect=[10, 15, 20, 25]))
        self.enterContext(patch.object(f.os, "sysconf", return_value=100, create=True))
        self.enterContext(patch.object(f.footprint, "rollup", side_effect=[1, 2, 3, 4, 5]))
        self.enterContext(patch.object(f, "high_water", return_value=9))
        run = f.trial("after", "bin", orders, self.pages, self.ref["rows"], 0)
        client.prose_session.assert_called_once_with(markdown=True, large_file=True)
        self.assertEqual([run[k] for k in f.STAGES], [1, 2, 3])
        self.assertEqual(run["counters"]["worker_ticks"], 5)
        self.assertEqual(run["vmhwm_kib"], 9)
        self.ref["rows"]["4"]["spider"][3] = "empty"
        with self.assertRaisesRegex(ValueError, "output drift on 4"):
            f.trial("after", "bin", orders, self.pages, self.ref["rows"], 0)


if __name__ == "__main__":
    unittest.main()
