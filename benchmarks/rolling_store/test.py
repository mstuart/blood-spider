"""Offline schedule, protocol and report checks with synthetic data."""

from collections import Counter
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from itertools import permutations
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

# A shared fixture already imports a different module named run.
spec = spec_from_file_location("store_runner", Path(__file__).with_name("run.py"))
r = module_from_spec(spec)
spec.loader.exec_module(r)


def synthetic():
    data = dict(config=r.config(), binaries=dict(spider="a" * 64, pool="b" * 64),
                spider="spider 0.60.0", python="3", linux="6", machine="x86_64",
                aiohttp="3", lxml="6", cpus=[0], groups={})
    url = "https://127.0.0.1:8888"
    digest, semantic = r.small.expected_output(url, 65)
    headers = {
        "pipe4": [["BSP1", 1], ["BSP1", 1]] + [["BSI1", 4]] * 16,
        "pipe16": [["BSP1", 1], ["BSP1", 1]] + [["BSI1", 16]] * 4,
        "store4": [["BSP1", 1], ["BSM1", 1]] + [["BSM2", 4]] * 16,
        "store16": [["BSP1", 1], ["BSM1", 1]] + [["BSM2", 16]] * 4,
    }
    for label, size in r.SIZES.items():
        bodies = r.small.fixture(size, 65)
        rows = []
        for block, i, case in r.plan():
            row = dict(case=case, block=block, round=i, rows=65, exit=0, requests=list(bodies),
                       connections=4, output_sha256=digest, semantic_sha256=semantic, quota_hits=0)
            if case == "peer":
                row["order"] = [0, *range(64, 0, -1)]
                row["output_sha256"] = r.small.peer_digest(url, row["order"])
            if block == "timing":
                scale = 3 if case == "peer" else 2 if case.startswith("pipe") else 1
                row.update(first_ns=1000000, child_ns=2000000, last_ns=2000000 + scale * 63000000,
                           elapsed_ns=scale * 80000000, cpu_us=scale * 50000)
            else:
                row.update(elapsed_ns=300000000, samples=[[5000, 1024, 0, 2000, 1]])
                if case != "peer":
                    row["samples"].append([10000, 1024, 2048 if case.startswith("pipe") else 512, 4096, 2])
            rows.append(row)
        data["groups"][label] = dict(origin=url, fixture=r.small.fixture_id(bodies), rows=rows,
                                     preflight=headers, summary=r.summary(rows))
    return json.loads(json.dumps(data))


class RollingStore(unittest.TestCase):
    def test_plan(self):
        timing, memory = {}, {}
        for block, i, case in r.plan():
            (timing if block == "timing" else memory).setdefault(i, []).append(case)
        self.assertEqual(memory, {0: r.CASES, 1: r.CASES[::-1]})
        self.assertEqual(list(timing), list(range(10)))
        for order in timing.values():
            self.assertCountEqual(order, r.CASES)
        for column in zip(*timing.values(), strict=True):
            self.assertCountEqual(column, r.CASES * 2)
        pairs = Counter(pair for order in timing.values() for pair in zip(order, order[1:]))
        self.assertEqual(pairs, Counter({pair: 2 for pair in permutations(r.CASES, 2)}))

    def test_toggle_only(self):
        paths = dict(spider="./spider", pool="./spider-pool")
        env = dict(SPIDER_POOL_MEMFD="1")
        site = Mock()
        clients = {"pipe4": "rolling4", "store4": "rolling4", "pipe16": "rolling16",
                   "store16": "rolling16", "peer": "peer"}
        with patch.object(r.small, "trial", return_value={}) as trial, patch.object(r.small, "check_row"):
            for case, client in clients.items():
                r.trial(site, 8192, ("timing", 3, case), paths, env)
                value = "2" if case.startswith("store") else "0"
                trial.assert_called_with(site, ("timing", 3, client), paths, dict(SPIDER_POOL_MEMFD=value))
        self.assertEqual(env, dict(SPIDER_POOL_MEMFD="1"))

    def test_paired_median(self):
        # Median of paired ratios differs from the ratio of separate medians.
        values = dict.fromkeys(("wall_pps", "steady_pps", "cpu_ms", "tree_pss_mib"), [4, 2, 3])
        base = dict.fromkeys(values, [2, 1, 5])
        stats = r.comparisons(values, base)
        self.assertEqual(stats["wall_pps"], dict(median=2, wins=2, rounds=3))
        self.assertEqual(stats["cpu_ms"], dict(median=0.5, wins=1, rounds=3))

    def test_report(self):
        data = synthetic()
        self.assertEqual(r.verify(data), 180)
        stats = data["groups"]["512 KiB"]["summary"]["store16"]
        self.assertEqual(stats["over_pipe"]["steady_pps"], dict(median=2, wins=10, rounds=10))
        self.assertEqual(stats["over_pipe"]["tree_pss_mib"], dict(median=2, wins=2, rounds=2))
        self.assertEqual(stats["over_peer"]["wall_pps"], dict(median=3, wins=10, rounds=10))
        self.assertIn("2.00 (10/10)", r.table(data))
        for mutate in (
            lambda g: g["preflight"]["store4"].pop(),
            lambda g: g["preflight"]["store16"][2].__setitem__(0, "BSI1"),
            lambda g: g["rows"].reverse(),
            lambda g: g["rows"].pop(),
            lambda g: g["rows"][0].update(case="store4"),
            lambda g: g["rows"][1].update(output_sha256="a" * 64),
            lambda g: g["rows"][2].update(semantic_sha256="a" * 64),
            lambda g: g["rows"][3]["requests"].pop(),
            lambda g: next(row for row in g["rows"] if row["case"] == "peer")["order"].reverse(),
            lambda g: g["rows"][-1]["samples"].pop(),
            lambda g: g["summary"]["store16"]["over_pipe"]["cpu_ms"].update(wins=0),
        ):
            copy = deepcopy(data)
            mutate(copy["groups"]["512 KiB"])
            with self.assertRaises(ValueError):
                r.verify(copy)


if __name__ == "__main__":
    unittest.main()
