"""Synthetic measurements and command checks. No clients, timers, or servers."""

from collections import Counter
from copy import deepcopy
from itertools import permutations
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_mixed as r


def synthetic():
    groups = {}
    n = r.peer.PAGES
    fixture = r.s.fixture_id(r.peer.documents("mixed", n))
    for scheme, jobs in r.GROUPS:
        url = f"{scheme}://127.0.0.1:12345"
        raw, semantic = r.s.reference.expected(url, n)
        rows = []
        for i, case in r.plan(scheme):
            # Start and finish 600 ms of overlapping waits after 20 ms.
            curve = [20_000_000] + [20_000_000 + (600_000_000 * k) // (n - 1)
                                    for k in r.milestones(n - 1)]
            hist = [50_000_000, 100_000_000] + [0] * (jobs - 2) + [450_000_000]
            rows.append(dict(case=case, block="timing", round=i, rows=n, requests=n + 1,
                             ms=1200 if case == "peer" else 1000, robots_ns=200_000_000,
                             cpu_ms=500, faults=100, rss_kib=4567, connections=jobs, quota_hits=i % 2,
                             service_ns=hist, curve_ns=curve, semantic_sha256=semantic,
                             output_sha256="c" * 64 if case == "peer" else raw))
        groups[r.peer.key("mixed", scheme, jobs)] = dict(origin=url, fixture=fixture, rows=rows,
                                                         summary=r.summary(rows, scheme, jobs))
    return dict(groups=groups, config=r.config(), binaries={"spider": "a" * 64, "pool": "b" * 64},
                python="3.12", linux="6", machine="x86_64", aiohttp="3", lxml="6", spider="spider 0.40.0")


class Mixed(unittest.TestCase):
    def test_balance(self):
        for scheme, cases in r.CASES.items():
            self.assertEqual([c for _, c in r.plan(scheme, True)], [cases[i] for i in (0, 1, 3, 2)])
            orders = [[c for j, c in r.plan(scheme) if j == i] for i in range(8)]
            for order in orders:
                self.assertCountEqual(order, cases)
            for col in zip(*orders, strict=True):
                self.assertEqual(Counter(col), Counter(cases * 2))
            pairs = Counter(pair for order in orders for pair in zip(order, order[1:]))
            self.assertEqual(pairs, Counter({pair: 2 for pair in permutations(cases, 2)}))

    def test_commands(self):
        paths = {"spider": "./spider", "pool": "./pool"}
        for scheme, jobs in r.GROUPS:
            url = f"{scheme}://127.0.0.1:12345"
            args = url, jobs, 1000, paths
            fixed = r.peer.command("spider", *args)
            self.assertEqual(r.command("fixed16", *args), fixed)
            self.assertEqual(r.command("peer", *args), r.peer.command("peer", *args))
            if scheme == "http":
                self.assertEqual(r.command("rolling16", *args), fixed + ["--rolling"])
                self.assertEqual(r.command("private16", *args), fixed + ["--rolling-per-worker"])
                invalid = "rolling64"
            else:
                self.assertEqual(fixed[-2:], ["--https-pool", "./pool"])
                fixed[fixed.index("--window") + 1] = "64"
                self.assertEqual(r.command("fixed64", *args), fixed)
                self.assertEqual(r.command("rolling64", *args), fixed + ["--rolling"])
                invalid = "rolling16"
            with self.assertRaises(ValueError):
                r.command(invalid, *args)

    def test_report(self):
        report = json.loads(json.dumps(synthetic()))
        self.assertEqual(r.verify(report), 128)
        self.assertIn("HTTPS × 16 | rolling64 | 1,000 | 1,250 | 200.0 | 500.0 | 1.20 | 1.25 | 8/8 | 1.00", r.table(report))
        stats = report["groups"]["mixed/http/4"]["summary"]["rolling16"]
        self.assertEqual(stats["quota_hits"], 4)
        self.assertEqual(stats["mean_ms"], dict(active=800, work=475, partial=75, gaps=50, outside=200))
        self.assertEqual(stats["curve_ms"][-1], 620)
        original = json.loads((r.peer.HERE / "results.json").read_bytes())
        self.assertEqual(report["config"]["sources"], original["config"]["sources"])
        k = "mixed/http/4"
        self.assertEqual(report["groups"][k]["fixture"], original["groups"][k]["fixture"])
        for mutate in (
            lambda g: g["rows"].pop(),
            lambda g: g["rows"].reverse(),
            lambda g: g["rows"][1].update(output_sha256="0" * 64),
            lambda g: g["rows"][2].update(semantic_sha256="0" * 64),
            lambda g: g["rows"][3].update(output_sha256="0" * 64),
            lambda g: g["rows"][0].update(cpu_ms=0),
            lambda g: g["rows"][0].update(robots_ns=999_000_000),
            lambda g: g["rows"][0].update(service_ns=[0] * 5),
            lambda g: g["rows"][0]["curve_ns"].reverse(),
            lambda g: g["rows"][0]["curve_ns"].pop(),
            lambda g: g["rows"][0]["curve_ns"].__setitem__(-1, 650_000_000),
            lambda g: g["summary"]["ratios"]["rolling16_over_peer"]["active_pps"].update(faster=0),
        ):
            changed = deepcopy(report)
            mutate(changed["groups"][k])
            with self.assertRaises(ValueError):
                r.verify(changed)


if __name__ == "__main__":
    unittest.main()
