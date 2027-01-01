"""Synthetic checks for the rolling HTTPS comparison. No live measurements."""

from collections import Counter
from copy import deepcopy
from io import BytesIO
from itertools import permutations
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_small as r
import observe


def synthetic():
    data = dict(config=r.config(), spider="spider 0.43.0", python="3", aiohttp="3",
                lxml="6", linux="6", machine="x86_64", groups={},
                binaries=dict(spider="a" * 64, pool="b" * 64))
    url = "https://127.0.0.1:8888"
    for name, size in r.SIZES.items():
        bodies = r.fixture(size, 65)
        rows = []
        for block, i, case in r.plan(size):
            digest, semantic = r.expected_output(url, 65)
            row = dict(block=block, round=i, case=case, rows=65, requests=list(bodies),
                       exit=0, connections=4, quota_hits=0, semantic_sha256=semantic)
            if case == "peer":
                row["order"] = [0, *range(64, 0, -1)]
                digest = r.peer_digest(url, row["order"])
            row["output_sha256"] = digest
            if block == "timing":
                factor = 2 if case == "peer" else 1
                row.update(first_ns=1000000, child_ns=2000000, last_ns=2000000 + 63000000 * factor,
                           elapsed_ns=80000000 * factor, cpu_us=50000)
            else:
                row.update(elapsed_ns=600000000, samples=[[5000, 1024, 0, 2000, 1]])
                if case != "peer":
                    row["samples"].extend([[10000, 2048, 1024, 4000, 2], [15000, 1024, 3072, 5000, 2]])
            rows.append(row)
        probe = None
        if name == "1.8 MiB":
            digest, semantic = r.expected_output(url, 16)
            probe = dict(block="probe", round=0, case="rolling64", exit=2, rows=16, connections=4,
                         requests=list(bodies)[:22], output_sha256=digest, semantic_sha256=semantic,
                         error="spider: crawl failed (CrawlError.Transport)")
        data["groups"][name] = dict(origin=url, fixture=r.fixture_id(bodies), rows=rows,
                                    summary=r.summary(rows, size), probe=probe)
    return json.loads(json.dumps(data))


class SmallRolling(unittest.TestCase):
    def test_sizes_and_balance(self):
        for size in r.SIZES.values():
            bodies = r.fixture(size, 65)
            self.assertEqual(len(bodies), 66)
            for i in range(1, 65):
                chunks = bodies[f"/p/{i}"]
                self.assertEqual(sum(map(len, chunks)), size)
                self.assertTrue(chunks[-1].endswith(f"<h1>Title {i}</h1>".encode()))
            clients = r.cases(size)
            self.assertEqual("rolling64" in clients, size <= 524288)
            timing, memory = {}, {}
            for block, i, case in r.plan(size):
                (timing if block == "timing" else memory).setdefault(i, []).append(case)
            self.assertEqual(memory, {0: clients, 1: clients[::-1]})
            for order in timing.values():
                self.assertCountEqual(order, clients)
            for col in zip(*timing.values(), strict=True):
                self.assertCountEqual(col, clients * 2)
            pairs = Counter(pair for order in timing.values() for pair in zip(order, order[1:]))
            self.assertEqual(pairs, Counter({pair: 2 for pair in permutations(clients, 2)}))

    def test_commands(self):
        paths = {"spider": "./spider", "pool": "./spider-pool"}
        url = "https://127.0.0.1:8765"
        for width in (4, 16, 64):
            cmd = r.command(f"rolling{width}", url, 65, paths)
            base = r.peer.command("spider", url, 4, 65, paths)
            base[base.index("--window") + 1] = str(width)
            self.assertEqual(cmd, base + ["--rolling"])
        self.assertEqual(r.command("peer", url, 65, paths), r.peer.command("peer", url, 4, 65, paths))

    def test_joint_sample_requires_exec_and_session(self):
        marker = Mock()
        marker.read_text.return_value = "33"
        with patch.object(observe.os, "getpid", return_value=10), \
                patch.object(observe.os, "getsid", return_value=10) as session, \
                patch.object(observe.os.path, "samefile", return_value=True) as helper:
            self.assertEqual(observe.group(22, marker, "pool"), {22, 33})
            helper.assert_called_once_with("/proc/33/exe", "pool")
            helper.return_value = False
            self.assertEqual(observe.group(22, marker, "pool"), {22})
            helper.return_value = True
            session.return_value = 30
            self.assertEqual(observe.group(22, marker, "pool"), {22})
            session.side_effect = ProcessLookupError
            self.assertEqual(observe.group(22, marker, "pool"), {22})
            marker.read_text.return_value = ""
            self.assertEqual(observe.group(22, marker, "pool"), {22})

    def test_complete_lines(self):
        chunks = [b"seed", b"\nfirst\nch", b"ild\n"]
        with patch.object(observe.timer, "clock", side_effect=[101, 103, 108]):
            pipe = Mock()
            pipe.read.side_effect = [*chunks, b""]
            result = observe.capture(pipe, 100)
        self.assertEqual(result, dict(first_ns=3, child_ns=3, last_ns=8, output="seed\nfirst\nchild\n"))
        with self.assertRaises(ValueError):
            observe.capture(BytesIO(b"seed\nfirst\nlast"), 0)

    def test_verify(self):
        data = synthetic()
        self.assertEqual(r.verify(data), 104)
        stats = data["groups"]["8 KiB"]["summary"]["rolling4"]
        self.assertEqual(stats["tree_pss_mib"], 4)
        self.assertEqual(stats["steady_pps"], 1000)
        self.assertEqual(stats["wall_pps"], 812.5)
        self.assertEqual(stats["over_peer"]["steady_pps"], dict(median=2, wins=8, rounds=8))
        self.assertNotIn("rolling64", data["groups"]["1.8 MiB"]["summary"])
        self.assertIn("exit 2, 16 rows", r.table(data))
        for mutate in (
            lambda g: g.update(fixture="bad"),
            lambda g: g["rows"].reverse(),
            lambda g: g["rows"].pop(),
            lambda g: g["rows"][0].update(exit=1),
            lambda g: g["rows"][0].update(first_ns=3000000),
            lambda g: g["rows"][1].update(child_ns=65000000),
            lambda g: g["rows"][2].update(output_sha256="0" * 64),
            lambda g: g["rows"][2]["order"].reverse(),
            lambda g: g["rows"][3].update(semantic_sha256="0" * 64),
            lambda g: g["rows"][3]["requests"].pop(),
            lambda g: g["rows"][-1].update(samples=[[5000, 1024, 0, 2000, 1]]),
            lambda g: g["rows"][-2]["samples"][0].__setitem__(3, 1),
            lambda g: g["summary"]["rolling4"].update(tree_pss_mib=5),
            lambda g: g["summary"]["rolling16"]["over_peer"]["wall_pps"].update(wins=9),
        ):
            copy = deepcopy(data)
            mutate(copy["groups"]["8 KiB"])
            with self.assertRaises(ValueError):
                r.verify(copy)
        for change in (dict(exit=0), dict(error="timed out"), dict(rows=19), dict(requests=[]),
                       dict(semantic_sha256="a" * 64), dict(wall_pps=12)):
            copy = deepcopy(data)
            copy["groups"]["1.8 MiB"]["probe"].update(change)
            with self.assertRaises(ValueError):
                r.verify(copy)


if __name__ == "__main__":
    unittest.main()
