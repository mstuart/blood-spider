"""Synthetic warm workers and a deterministic clock, without a corpus or binaries."""

import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paired
import protocol as p
import blood_spider


class PairedTest(unittest.TestCase):
    def setUp(self):
        keys = list("abcdef")
        self.pages = {k: (k, "") for k in keys}
        self.files = {name: Mock() for name in paired.NAMES}
        self.workers = {}
        self.calls = []
        env = dict(versions=paired.PAIRS["48-49"], python="3.12.0",
                   binary_sha256={n: p.digest(n) for n in paired.NAMES},
                   client_sha256=p.digest(paired.mixed.CLIENT.read_bytes()))
        self.reference = dict(environment=env, rows={
            k: {n: [1, 0, 0, "ok", p.digest(n + k)] for n in paired.NAMES} for k in keys})

        def reply(name, batch):
            key, = batch
            self.calls.append((name, key))
            return [SimpleNamespace(ok=True, value=name + key, error=None)]

        for name, path in self.files.items():
            path.read_bytes.return_value = name.encode()
            worker = MagicMock()
            worker.prose_session.return_value.__enter__.return_value.prose_many.side_effect = (
                lambda batch, n=name: reply(n, batch))
            self.workers[path] = worker
        self.enterContext(patch.object(blood_spider, "Spider", side_effect=self.workers.get))
        self.enterContext(patch.object(p, "inputs", return_value=(keys, {}, set(), "")))
        self.enterContext(patch.object(p.prospective, "load_pages", return_value=self.pages))
        self.enterContext(patch.object(paired.platform, "python_version", return_value=env["python"]))
        self.enterContext(patch.object(paired.platform, "platform", return_value="synthetic"))
        self.versions = self.enterContext(patch.object(paired.subprocess, "check_output",
                                                      side_effect=env["versions"].values()))
        self.enterContext(patch.object(paired, "cpu_stat", return_value=dict.fromkeys(paired.COUNTERS, 0)))
        ticks = [0, 1] * 2 + [0, 8, 0, 4, 0, 2, 0, 6] * 5
        self.enterContext(patch.object(paired, "perf_counter_ns", side_effect=ticks))

    def test_rounds(self):
        data = paired.measure(self.files, Mock(), self.reference)
        paired.verify(data, self.reference)
        for worker in self.workers.values():
            worker.prose_session.assert_called_once_with(markdown=True, large_file=True)
        self.assertEqual(self.calls, [(n, k) for i in range(11)
                                      for n in (paired.NAMES if not i or i % 2 else paired.NAMES[::-1])
                                      for k in p.page_order(self.pages, i)])
        summary = data["summary"]
        self.assertEqual(summary["median_wall_ns"], {"baseline": 7, "spider": 3})
        self.assertEqual(summary["paired_median_baseline_ns_over_spider_ns"], 2.5)
        self.assertEqual(summary["spider_faster_rounds"], 10)
        for change in (lambda d: d["rounds"].pop(),
                       lambda d: d["rounds"][0].reverse(),
                       lambda d: d["rounds"][2][0].__setitem__(1, 0),
                       lambda d: d["rounds"][3][1].__setitem__(2, p.digest("wrong")),
                       lambda d: d["rounds"][4][1][3].update(nr_throttled=-1),
                       lambda d: d["summary"].update(spider_faster_rounds=0)):
            broken = copy.deepcopy(data)
            change(broken)
            with self.assertRaises(ValueError):
                paired.verify(broken, self.reference)

    def test_cpu_clocks_are_per_process_and_complete(self):
        with patch.object(Path, "read_bytes", return_value=b"30 (a ) b) S " + b"0 " * 10 + b"102 13 7"):
            self.assertEqual(paired.worker_ticks(MagicMock()), 115)
        with (patch.object(paired, "worker_ticks", side_effect=[1, 6, 7, 10, 1, 4, 7, 12] * 5),
                patch.object(paired.os, "sysconf", return_value=100, create=True)):
            data = paired.measure(self.files, Mock(), self.reference, cpu=True)
        paired.verify(data, self.reference)
        self.assertEqual(data["summary"]["median_worker_ms"], {"baseline": 50, "spider": 30})
        self.assertEqual(data["summary"]["spider_less_cpu_rounds"], 10)
        for change in (lambda c: c.pop("clock_hz"), lambda c: c.update(clock_hz=50),
                       lambda c: c.update(worker_ticks=0), lambda c: c.clear()):
            broken = copy.deepcopy(data)
            change(broken["rounds"][0][0][3])
            with self.assertRaises(ValueError):
                paired.summarize(broken, self.reference)

    def test_reader_identity(self):
        self.files["baseline"].read_bytes.return_value = b"other"
        with self.assertRaisesRegex(ValueError, "baseline changed"):
            paired.measure(self.files, Mock(), self.reference)
        self.versions.assert_not_called()
        self.files["baseline"].read_bytes.return_value = b"baseline"
        self.versions.side_effect = ["unexpected"]
        with self.assertRaisesRegex(ValueError, "version"):
            paired.measure(self.files, Mock(), self.reference)

    def test_output_drift(self):
        row = self.reference["rows"]["b"]["spider"]
        for stamp in (["empty", row[4]], ["ok", p.digest("other")]):
            row[3:] = stamp
            self.versions.side_effect = self.reference["environment"]["versions"].values()
            with self.assertRaisesRegex(ValueError, "output drift on b"):
                paired.measure(self.files, Mock(), self.reference)


if __name__ == "__main__":
    unittest.main()
