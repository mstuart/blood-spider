"""Offline checks using tiny fixtures and simulated child processes."""

import json
import sys
import unittest
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare as c


class Comparison(unittest.TestCase):
    def test_archived_bytes(self):
        archive = json.loads((c.HERE.parent / "refill_memory/results.json").read_bytes())
        self.assertEqual(c.m.WORKS, {"small": (961, 0), "medium": (257, 504000)})
        for name, (count, _) in c.m.WORKS.items():
            group = archive["groups"][name + "/http"]
            row = next(r for r in group["rows"] if r["case"] == "rolling")
            self.assertEqual(c.expected(group["origin"], count), (row["output_sha256"], row["semantic_sha256"]))

    def simulate(self, failure=False):
        paths = {"before": Path(__file__), "after": Path(c.__file__)}
        calls = []

        def origin(scheme, tls, pages):
            self.assertEqual((scheme, tls), ("http", None))
            return nullcontext(SimpleNamespace(url="http://127.0.0.1:8012", pages=pages))

        def trial(site, mode, binaries, env):
            cmd = c.m.command(site, mode, binaries)
            calls.append((cmd[0], "--rolling" in cmd))
            if failure:
                raise ValueError("child failed")
            count = len(site.pages)
            for option, value in {"--jobs": 4, "--window": 16, "--limit": count,
                                  "--delay-ms": 0, "--retries": 0}.items():
                self.assertEqual(cmd[cmd.index(option) + 1], str(value))
            raw, semantic = c.expected(site.url, count)
            return dict(case=mode, elapsed_ns=10_000_000 + len(calls) * 1000, active_ns=9_000_000,
                        samples=[[100, 7, 0, 9, 1], [5100, 10, 0, 12, 1]], maxrss_kib=12,
                        requests=count + 1, rows=count, connections=4, output_sha256=raw,
                        semantic_sha256=semantic, quota_hits=0)

        with patch.object(c.subprocess, "check_output", return_value="spider 0.28.0"), \
                patch.object(c.m, "origin", origin), patch.object(c.m, "trial", trial):
            if failure:
                with self.assertRaisesRegex(ValueError, "child failed"):
                    c.live(paths)
                self.assertEqual(len(calls), 1)
                return
            data = c.live(paths)
        for start in (0, 36):
            orders = Counter(tuple(calls[i:i + 3]) for i in range(start, start + 36, 3))
            self.assertEqual(len(orders), 6)
            for order, n in orders.items():
                self.assertEqual(n, 2)
                self.assertCountEqual(order, [(paths["before"], True), (paths["after"], True),
                                              (paths["after"], False)])
        return json.dumps(data)

    @patch.object(c.m, "WORKS", {"small": (7, 0), "medium": (6, 40)})
    def test_report(self):
        serialized = self.simulate()
        self.assertEqual(c.verify(json.loads(serialized)), 72)
        for key, bad in dict(mode="window16", binary_sha256="0" * 64, elapsed_ns=1, active_ns=True,
                             maxrss_kib=0, samples=[[1, 9, 0, 4, 1]], tree_pss_kib=9, complete_samples=1,
                             rows=5, requests=9, connections=3, quota_hits=-1, output_sha256="0" * 64,
                             semantic_sha256="1" * 64, error="failed", round=False).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                data = json.loads(serialized)
                data["groups"]["small"]["rows"][0][key] = bad
                c.verify(data)
        for mutate in (lambda g: g["rows"].reverse(), lambda g: g["rows"].pop(),
                       lambda g: g["summary"]["after_fixed"].update(active_ms=10),
                       lambda g: g.update(origin="http://127.0.0.1:8013"), lambda g: g.update(fixture=[])):
            with self.assertRaises(ValueError):
                data = json.loads(serialized)
                mutate(data["groups"]["medium"])
                c.verify(data)

    @patch.object(c.m, "WORKS", {"small": (7, 0)})
    def test_abort(self):
        self.simulate(failure=True)


if __name__ == "__main__":
    unittest.main()
