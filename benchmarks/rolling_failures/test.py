"""Check the fixture, command matrix and report using only synthetic measurements."""

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_failures as r


def synthetic():
    groups = {}
    for scheme in r.WINDOW:
        url = f"{scheme}://127.0.0.1:12345"
        stats, digests = r.expected(url, r.PAGES)
        rows = []
        for block, i, case in r.plan():
            client = "peer" if case == "peer" else "spider"
            row = dict(block=block, round=i, case=case, exit=1, requests=r.PAGES + 1, rows=stats["succeeded"],
                       connections=r.JOBS, service_ns=[0] * r.JOBS + [250_000_000], quota_hits=i % 2,
                       ms=1000 if case == "rolling" else 1200, robots_ns=200_000_000,
                       output_sha256=digests[client], stats_sha256=r.network.sha(r.encode(stats)))
            if block == "timing":
                row.update(cpu_ms=500, rss_kib=8000)
            else:
                helper = 4000 if scheme == "https" and client == "spider" else 0
                row.update(samples=[[50, 1200, 0, 1000], [5500, 9000, helper, 8192 + helper]])
            rows.append(row)
        groups[scheme] = dict(origin=url, stats=stats, rows=rows, summary=r.summary(rows, scheme))
    return dict(config=r.config(), groups=groups, fixture=r.fixture_id(), machine="x86_64",
                binaries={"spider": "a" * 64, "pool": "b" * 64},
                python="3.12", aiohttp="3", lxml="6", linux="6", spider="spider 0.50.0")


class Partial(unittest.TestCase):
    def test_balance(self):
        for block in ("timing", "memory"):
            orders = [[c for b, j, c in r.plan() if b == block and j == i] for i in range(6)]
            self.assertEqual(len(set(map(tuple, orders))), 6)
            for col in zip(*orders, strict=True):
                self.assertEqual(Counter(col), Counter(r.CASES * 2))
            for case in ("fixed", "peer"):
                self.assertEqual(sum(order.index(case) < order.index("rolling") for order in orders), 3)

    def test_commands(self):
        paths = {"spider": "./spider", "pool": "./pool"}
        for scheme, width in r.WINDOW.items():
            args = f"{scheme}://127.0.0.1:12345", r.PAGES, paths, "stats"
            cmd = r.command("fixed", *args)
            self.assertEqual(r.command("rolling", *args), cmd + ["--rolling"])
            self.assertIn("--stream", cmd)
            self.assertIn("--keep-going", cmd)
            self.assertEqual("--https-pool" in cmd, scheme == "https")
            self.assertEqual(cmd[cmd.index("--window") + 1], str(width))
            self.assertEqual(cmd[cmd.index("--jobs") + 1], r.command("peer", *args)[-2])

    def test_fixture(self):
        url = "https://127.0.0.1:12345"
        stats, _ = r.expected(url, r.SMALL, 24)
        self.assertEqual(stats, dict(attempted=24, succeeded=22, skipped=0, failed=2, pending=42,
                                     failures=[dict(index=i, depth=1, kind="http", status=status)
                                               for i, status in ((19, 404), (23, 503))]))
        responses = r.wires(r.mixed.documents("mixed", r.PAGES))
        self.assertEqual(Counter(int(raw.split(b" ", 2)[1]) for raw in responses.values()),
                         {200: 907, 404: 51, 503: 43})
        self.assertTrue(responses["/p/999"].startswith(b"HTTP/1.1 404 "))
        self.assertIn(b"Title 999", responses["/p/999"])

    def test_report(self):
        report = json.loads(json.dumps(synthetic()))
        self.assertEqual(r.verify(report), 72)
        self.assertIn("HTTP fixed | 1.200 (6/6) | 1.250 (6/6) | 1.000 (0/6)", r.table(report))
        for change in (
            lambda g: g["rows"].pop(),
            lambda g: g["rows"].reverse(),
            lambda g: g["rows"][0].update(exit=0),
            lambda g: g["rows"][0].update(requests=1000),
            lambda g: g["rows"][1].update(rows=1000),
            lambda g: g["rows"][0].update(output_sha256="0" * 64),
            lambda g: g["rows"][2].update(output_sha256="0" * 64),
            lambda g: g["rows"][1].update(stats_sha256="0" * 64),
            lambda g: g["stats"]["failures"].reverse(),
            lambda g: g["stats"]["failures"][-1].update(status=503),
            lambda g: g["rows"][0].update(robots_ns=1_200_000_000),
            lambda g: g["rows"][1].update(service_ns=[0] * (r.JOBS + 1)),
            lambda g: g["rows"][4]["samples"].pop(),
            lambda g: g["summary"]["rolling_over_fixed"]["pps"].update(wins=0),
        ):
            changed = deepcopy(report)
            change(changed["groups"]["https"])
            with self.assertRaises(ValueError):
                r.verify(changed)


if __name__ == "__main__":
    unittest.main()
