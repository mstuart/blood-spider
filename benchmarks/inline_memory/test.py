"""Check the inline memory report and budget without running Spider."""

from copy import deepcopy
import importlib.util
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

# The shared fixtures already expose a module called run.
spec = importlib.util.spec_from_file_location("experiment", Path(__file__).with_name("run.py"))
exp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exp)
sys.path.insert(0, str(exp.HERE))
import sample

p = exp.p
HASHES = dict(before="a" * 64, after="b" * 64, pool="c" * 64)


def synthetic():
    report = dict(config=exp.config(), python="3.12", linux="6", machine="x86_64",
                  versions=dict.fromkeys(p.BUILDS, "spider 0.38.0"), sha256=HASHES, groups={})
    origin = "https://127.0.0.1:8123"
    for name, (window, extra) in exp.PROFILES.items():
        count = 1 + exp.WINDOWS * window
        expected = p.reference.expected(origin, count)[0]
        rows = []
        for i, mode, build in p.plan():
            # Median of paired ratios is 1/2, ratio of medians is 1/4.
            if build == "before":
                anon = 200 if i < 4 else 400
            else:
                anon = 100 if i < 8 else 400
            rows.append(dict(round=i, mode=mode, build=build, binary_sha256=HASHES[build],
                             pool_sha256=HASHES["pool"], rows=count, requests=count + 1,
                             connections=4, output_sha256=expected, quota_hits=0,
                             elapsed_ns=15_000_000, cli_cpu_ns=8_000_000, total_cpu_us=12000,
                             cli_rss_kib=3500, pool_rss_kib=9000, samples=2, last_gap_ns=3_000_000,
                             trace=[[6_000_000, 900, 80], [12_000_000, 500 + anon, anon]]))
        report["groups"][name] = dict(origin=origin, fixture=list(p.m.fingerprint(count, extra)),
                                      rows=rows, summary=exp.summary(rows))
    return json.loads(p.canonical(report))


class Inline(unittest.TestCase):
    def test_workloads(self):
        self.assertEqual(exp.PROFILES, {"medium": (64, 504000), "large": (17, 1880000)})
        self.assertEqual(exp.WINDOWS, 4)
        for window, padding in exp.PROFILES.values():
            count = 1 + window * exp.WINDOWS
            pages = p.m.documents(count, padding)
            exp.check_budget(pages, window)
            site = SimpleNamespace(pages=pages, url="https://127.0.0.1:8134")
            paths = dict(spider="spider", pool="spider-pool")
            buffered = exp.command(site, "buffered", paths, window)
            rolling = exp.command(site, "rolling", paths, window)
            self.assertEqual(buffered[buffered.index("--window") + 1], str(window))
            self.assertEqual(buffered[buffered.index("--limit") + 1], str(count))
            self.assertEqual(rolling, buffered[:-2] + ["--rolling"] + buffered[-2:])
            del site, pages

    def test_limits(self):
        for window, children, padding in [(16, 16, 504000), (17, 18, 504000), (17, 17, 0),
                                           (17, 17, 2000000), (17, 17, 2100000)]:
            with self.subTest(window=window, children=children, padding=padding):
                with self.assertRaises(ValueError):
                    exp.check_budget(p.m.documents(children + 1, padding), window)

    def test_rollup(self):
        with TemporaryDirectory() as folder:
            cli = Path(folder)
            path = cli / "smaps_rollup"
            path.write_text("[rollup]\nRss: 120 kB\nAnonymous: 56 kB\nAnonHugePages: 0 kB\n")
            self.assertEqual(sample.resident(cli), (120, 56))
            path.write_text("")
            with self.assertRaises(ProcessLookupError):
                sample.resident(cli)

    @patch.object(exp, "PROFILES", {"medium": (64, 0), "large": (17, 1)})
    def test_report(self):
        report = synthetic()
        self.assertEqual(exp.verify(report), 96)
        for group in report["groups"].values():
            for mode in p.MODES:
                summary = group["summary"][mode]
                self.assertEqual(summary["after_over_before"]["cli_anon_kib"],
                                 dict(ratio=.5, lower=8, equal=4))
                self.assertEqual(summary["before"]["cli_other_at_anon_peak_kib"], 500)
        for change in ("summary", "coverage", "hash", "settings", "fixture", "order", "origin",
                       "missing", "digest", "trace", "stamp", "gap", "counter", "anon"):
            bad = deepcopy(report)
            g = bad["groups"]["large"]
            row = g["rows"][0]
            if change == "summary":
                g["summary"]["buffered"]["before"]["cli_anon_kib"] = 123
            elif change == "coverage":
                del bad["groups"]["medium"]
            elif change == "hash":
                row["binary_sha256"] = HASHES["after"]
            elif change == "settings":
                bad["config"]["profiles"]["large"]["window"] = 64
            elif change == "fixture":
                g["fixture"][0] += 1
            elif change == "order":
                g["rows"].reverse()
            elif change == "origin":
                g["origin"] = "https://127.0.0.1:65536"
            elif change == "missing":
                g["rows"].pop()
            elif change == "digest":
                row["output_sha256"] = "0" * 64
            elif change == "trace":
                row["trace"].pop()
            elif change == "stamp":
                row["trace"][0][0] = 8_000_000
            elif change == "gap":
                row["last_gap_ns"] = 1
            elif change == "counter":
                row["trace"][0][2] = True
            elif change == "anon":
                row["trace"][0][2] = 901
            with self.subTest(change=change), self.assertRaises(ValueError):
                exp.verify(bad)


if __name__ == "__main__":
    unittest.main()
