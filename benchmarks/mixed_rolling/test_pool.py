"""Check the HTTPS helper comparison without running a server or client."""

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_pool as c


def synthetic():
    url = "https://127.0.0.1:3210"
    n = c.peer.PAGES
    output, semantic = c.s.reference.expected(url, n)
    curve = [20_000_000] + [20_000_000 + 400_000_000 * k // (n - 1)
                            for k in c.mixed.milestones(n - 1)]
    rows = []
    for i, case, pool in c.plan():
        before = pool == "before"
        rows.append(dict(case=case, pool=pool, round=i, block="timing", requests=n + 1, rows=n,
                         ms=1200 if before else 1000, robots_ns=200_000_000, cpu_ms=600 if before else 300,
                         connections=199 + i % 2 if before else 16, faults=15, rss_kib=2000, quota_hits=0,
                         curve_ns=curve, service_ns=[0] * 16 + [400_000_000],
                         output_sha256=output, semantic_sha256=semantic))
    return dict(config=c.config(), origin=url, fixture=c.s.fixture_id(c.peer.documents("mixed", n)),
                binaries=dict(spider="a" * 64, before="b" * 64, after="c" * 64),
                spider="spider 1.0.0", python="3.12", linux="6", machine="x86_64",
                rows=rows, summary=c.summary(rows))


class Pool(unittest.TestCase):
    def test_plan(self):
        slots = list(c.plan())
        self.assertEqual(len(slots), 32)
        self.assertEqual(list(c.plan(True)), slots[:4])
        for i in range(8):
            cases = ["fixed16", "rolling64"] if i % 4 < 2 else ["rolling64", "fixed16"]
            helpers = ["before", "after"] if i % 2 == 0 else ["after", "before"]
            self.assertEqual(slots[4*i:4*i+4], [(i, case, h) for case in cases for h in helpers])
        for j in range(4):
            self.assertEqual(set(Counter((case, pool) for _, case, pool in slots[j::4]).values()), {2})

    def test_report(self):
        data = json.loads(json.dumps(synthetic()))
        self.assertEqual(c.verify(data), 32)
        table = c.table(data)
        self.assertIn("fixed16 | before | 199 × 4, 200 × 4 | 833 | 1,000 | 600.0", table)
        self.assertIn("rolling64 | 1.200 | 8/8 | 1.250 | 8/8 | 0.500", table)
        for mutate in (
            lambda d: d["binaries"].update(after=d["binaries"]["before"]),
            lambda d: d["config"].update(jobs=4),
            lambda d: d["rows"].pop(),
            lambda d: d["rows"][0].update(pool="after"),
            lambda d: d["rows"][0].update(case="rolling64"),
            lambda d: d["rows"][0].update(output_sha256="f" * 64),
            lambda d: d["rows"][0].update(connections=16),
            lambda d: d["summary"]["fixed16"]["after_over_before"].update(cpu_ms=1),
        ):
            changed = deepcopy(data)
            mutate(changed)
            with self.assertRaises(ValueError):
                c.verify(changed)

    def test_paired_ratios(self):
        rows = synthetic()["rows"]
        for row in rows:
            if row["case"] == "rolling64":
                i = row["round"]
                row["cpu_ms"] = (i + 1) if row["pool"] == "before" or i < 5 else 1
        # Five paired ties produce a median ratio of one even though the
        # individual CPU medians differ.
        stats = c.summary(rows)["rolling64"]
        self.assertNotEqual(stats["before"]["cpu_ms"], stats["after"]["cpu_ms"])
        self.assertEqual(stats["after_over_before"]["cpu_ms"], 1)


if __name__ == "__main__":
    unittest.main()
