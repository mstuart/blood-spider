"""Offline checks for the two-client comparison. Uses only synthetic measurements."""

import copy
import json
from pathlib import Path
import sys
from threading import Lock
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_peer as r


def synthetic():
    groups = {}
    for profile, scheme, jobs in r.GROUPS:
        url = f"{scheme}://127.0.0.1:12345"
        outputs = r.s.reference.expected(url, r.PAGES)
        rows = []
        for block, i, case in r.plan():
            pooled = scheme == "https" and case == "spider"
            stats = dict(cpu_ms=25, rss_kib=4567, faults=890)
            if block == "memory":
                stats = dict(samples=[[1000, 500, 0, 300], [9000, 400, 200 if pooled else 0, 400]])
            histogram = [100, 200_000_000] + [0] * (jobs - 1) if profile == "mixed" else []
            rows.append(dict(stats, block=block, round=i, case=case, ms=250 if case == "spider" else 300,
                             requests=r.PAGES + 1, rows=r.PAGES, robots_ns=10_000_000, quota_hits=i % 2,
                             connections=jobs + int(pooled), service_ns=histogram, output_sha256=outputs[0],
                             semantic_sha256=outputs[1]))
        groups[r.key(profile, scheme, jobs)] = dict(origin=url, rows=rows,
            fixture=r.s.fixture_id(r.documents(profile, r.PAGES)), summary=r.summary(rows, scheme, jobs))
    return dict(groups=groups, config=r.config(), binaries={"spider": "a" * 64, "pool": "b" * 64},
                python="3.12", linux="6", machine="x86_64", aiohttp="3", lxml="6", spider="spider 0.38.0")


class Comparison(unittest.TestCase):
    def test_workloads(self):
        self.assertEqual(r.s.fixture_id(r.documents("narrow", 1000)), list(r.s.fingerprint(1000, 0)))
        self.assertEqual(r.s.fixture_id(r.documents("mixed", 1000))[0], 17774797)
        self.assertEqual(sum(r.delays(1000).values()), 1472)

    def test_plan(self):
        for block, rounds in r.ROUNDS.items():
            pairs = [case for kind, _, case in r.plan() if kind == block]
            self.assertEqual(pairs[::2].count("spider"), rounds // 2)
            self.assertEqual(pairs[1::2].count("spider"), rounds // 2)

    def test_origin_overlap(self):
        site = SimpleNamespace(lock=Lock(), active=0, peak=2, wait={"a": 1, "b": 1, "c": 1},
                               spans={"a": (1, 2_000_001), "b": (2, 1_000_002), "c": (3_000_001, 4_000_001)})
        self.assertEqual(r.service(site, 0, 2), [1_000_000, 2_000_000, 1_000_000])
        with self.assertRaisesRegex(ValueError, "excess origin concurrency"):
            r.service(site, 0, 1)
        del site.spans["b"]
        with self.assertRaisesRegex(ValueError, "incomplete service"):
            r.service(site, 0, 2)

    def test_samples(self):
        row = {"ms": 100, "samples": [[1, 120, 0, 70], [10, 100, 80, 160], [23, 110, 70, 140]]}
        self.assertEqual(r.memory(row, True), dict(client_rss_kib=120, pool_rss_kib=80,
                                                  complete_samples=2, tree_pss_kib=160))
        with self.assertRaisesRegex(ValueError, "process memory"):
            r.memory(row, False)
        row["samples"] = row["samples"][:1]
        with self.assertRaisesRegex(ValueError, "complete client tree"):
            r.memory(row, True)

    @patch.object(r, "PAGES", 101)
    def test_full_report(self):
        data = json.loads(json.dumps(synthetic()))
        self.assertEqual(r.verify(data), 128)
        name = "mixed/https/16"
        summary = data["groups"][name]["summary"]
        self.assertEqual(summary["spider_over_peer_pps"], {"median": 1.2, "faster": 6})
        self.assertEqual(summary["timing_peer"]["quota_hits"], 3)
        self.assertEqual(summary["memory_spider"]["pool_rss_kib"], 200)
        self.assertNotIn("pool_rss_kib", summary["memory_peer"])
        for mutate in (
            lambda g: g["rows"].pop(),
            lambda g: g["rows"].reverse(),
            lambda g: g.update(origin="http://127.0.0.1:12345"),
            lambda g: g["summary"]["timing_peer"].update(pps=99),
            lambda g: g["rows"][0].update(output_sha256="0" * 64),
            lambda g: g["rows"][1].update(semantic_sha256="0" * 64),
            lambda g: g["rows"][0].update(service_ns=[1] * 17),
            lambda g: g["rows"][-1].update(samples=[[1, 10, 11, 22]]),
        ):
            changed = copy.deepcopy(data)
            mutate(changed["groups"][name])
            with self.assertRaises(ValueError):
                r.verify(changed)


if __name__ == "__main__":
    unittest.main()
