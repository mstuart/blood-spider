"""Check the protocol, paired metrics and offline verification without Spider."""

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paired as p

HASHES = dict(before="a" * 64, after="b" * 64, pool="c" * 64)


def synthetic():
    report = dict(config=p.config(), python="3.12", linux="6", machine="x86_64",
                  versions=dict.fromkeys(p.BUILDS, "spider 0.36.0"), sha256=HASHES, groups={})
    origin = "https://127.0.0.1:8123"
    for name, (count, extra) in p.m.WORKS.items():
        expected = p.reference.expected(origin, count)[0]
        rows = []
        for i, mode, build in p.plan():
            # Median matched ratio 1/2, ratio of medians 1/4.
            if build == "before":
                cli = 2 if i < 4 else 4
            else:
                cli = 1 if i < 8 else 4
            rows.append(dict(round=i, mode=mode, build=build, binary_sha256=HASHES[build],
                             pool_sha256=HASHES["pool"], rows=count, requests=count + 1,
                             connections=4, output_sha256=expected, quota_hits=i % 2,
                             elapsed_ns=100_000_000 if build == "before" else 80_000_000,
                             cli_cpu_ns=cli * 1_000_000, total_cpu_us=(cli + 5) * 1000,
                             cli_rss_kib=3500, pool_rss_kib=9000, samples=10, last_gap_ns=500_000))
        report["groups"][name] = dict(origin=origin, fixture=list(p.m.fingerprint(count, extra)),
                                      rows=rows, summary=p.summary(rows))
    return report


class Paired(unittest.TestCase):
    def test_order(self):
        plan = list(p.plan())
        self.assertEqual(len(plan), 48)
        for pos in range(4):
            self.assertEqual(Counter((m, b) for _, m, b in plan[pos::4]),
                             Counter({(m, b): 3 for m in p.MODES for b in p.BUILDS}))
        for a, b in zip(plan[::2], plan[1::2], strict=True):
            self.assertEqual(a[:2], b[:2])
            self.assertNotEqual(a[2], b[2])

    def test_fixtures(self):
        self.assertEqual(p.m.WORKS, {"small": (961, 0), "medium": (257, 504000)})
        for name, (count, extra) in p.m.WORKS.items():
            self.assertEqual((count - 1) % 64, 0)
            size = len(p.m.documents(2, extra)["/p/1"])
            self.assertEqual(size >= 262144, name == "medium")
            self.assertLess((size + 2) * 64, 32 * 1024**2)

    @patch.dict(p.m.WORKS, small=(18, 0), medium=(18, 16))
    def test_report(self):
        report = json.loads(p.canonical(synthetic()))
        self.assertEqual(p.verify(report), 96)
        group = report["groups"]["medium"]
        for mode in p.MODES:
            summary = group["summary"][mode]
            self.assertEqual(summary["before"]["quota_hits"], 6)
            self.assertEqual(summary["after"]["pool_cpu_ms"], 5)
            pairs = summary["after_over_before"]
            self.assertEqual(pairs["cli_cpu_ms"], dict(ratio=.5, lower=8, equal=4))
            self.assertEqual(pairs["pages_per_second"]["ratio"], 1.25)
            self.assertEqual(pairs["elapsed_ms"]["ratio"], .8)
        for edit in ("origin", "fixture", "summary", "order", "coverage", "build", "count", "source"):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                bad = deepcopy(report)
                g = bad["groups"]["medium"]
                if edit == "origin":
                    g["origin"] = "http://127.0.0.1:8123"
                elif edit == "fixture":
                    g["fixture"][0] += 1
                elif edit == "summary":
                    g["summary"]["buffered"]["after_over_before"]["cli_cpu_ms"]["ratio"] = .25
                elif edit == "order":
                    g["rows"].reverse()
                elif edit == "coverage":
                    del bad["groups"]["small"]
                elif edit == "build":
                    bad["sha256"]["after"] = HASHES["before"]
                elif edit == "count":
                    g["rows"].pop()
                elif edit == "source":
                    bad["config"]["sources"]["clock"] = "0" * 64
                p.verify(bad)

    @patch.dict(p.m.WORKS, small=(18, 0), medium=(18, 16))
    def test_invalid_trial(self):
        row = synthetic()["groups"]["small"]["rows"][0]
        for key, value in dict(round=False, build="after", mode="rolling", connections=5,
                               binary_sha256=HASHES["after"], pool_sha256=HASHES["before"],
                               requests=18, rows=17, samples=0, quota_hits=-1, last_gap_ns=95_000_000,
                               cli_cpu_ns=7_000_000, total_cpu_us=True, cli_rss_kib=0, pool_rss_kib=-1,
                               output_sha256="0" * 64, extra=1).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                p.check_row({**row, key: value}, next(p.plan()), 18, row["output_sha256"], HASHES)


if __name__ == "__main__":
    unittest.main()
