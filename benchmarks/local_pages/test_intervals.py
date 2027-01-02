"""Check interval estimates using synthetic reports only."""

import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import intervals
from test_diff import report, result


def pages(n):
    rows = []
    for kind in ("article", "mixed"):
        for i in range(1, n + 1):
            for j in range(1, i + 1):
                rows.append({
                    "kind": kind, "site": f"site{i:02}", "id": str(len(rows)),
                    "html_sha256": f"{len(rows):064x}", "reference_sha256": "f" * 64,
                    "spider": dict(result(j / 16), four=(11 - j) / 16),
                    "trafilatura": dict(result(0.5), four=0.25),
                })
    return rows


def expected(kind, seed):
    # Site i contains i observations. Mean j on the site is (i+1)/2.
    # Compute the expected paired endpoints without the report scorer.
    rng = Random(seed)
    means = []
    for _ in range(10_000):
        sites = rng.choices(range(1, 11), k=10)
        if kind == "article":
            means.append(sum(i * (i + 1) for i in sites) / (2 * sum(sites)))
        else:
            means.append(sum(i + 1 for i in sites) / 20)
    word = sorted(j / 16 - 0.5 for j in means)
    four = sorted((11 - j) / 16 - 0.25 for j in means)
    for values in (word, four):
        if kind == "article":
            # Inclusive linear interpolation at 0.025 and 0.975 of 9,999.
            yield [values[249] * .025 + values[250] * .975,
                   values[9749] * .975 + values[9750] * .025]
        else:
            yield [values[249], values[9749]]


class IntervalTests(unittest.TestCase):
    def run_cli(self, *reports, code=0):
        with TemporaryDirectory() as folder:
            args = []
            for i, data in enumerate(reports):
                path = Path(folder) / f"private{i}.json"
                path.write_text(json.dumps(data), encoding="utf-8")
                args.append(str(path))
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                if code == 2:
                    with self.assertRaises(SystemExit) as failure:
                        intervals.main(args)
                    self.assertEqual(failure.exception.code, code)
                    self.assertEqual(out.getvalue(), "")
                    self.assertNotIn("private", err.getvalue())
                    return
                self.assertEqual(intervals.main(args), code)
            return json.loads(out.getvalue())

    def test_cluster_weights_endpoints_and_row_order(self):
        rows = pages(10)
        output = self.run_cli(report(rows))
        self.assertEqual(output, self.run_cli(report(rows[::-1])))
        self.assertEqual(output["comparison"], "spider_minus_trafilatura")
        self.assertEqual(output["draws"], 10_000)
        for kind, seed, mean_j in (("article", 1400, 4), ("mixed", 6600, 3.25)):
            group = output["summary"][kind]
            self.assertEqual((group["pages"], group["sites"], group["seed"]), (55, 10, seed))
            self.assertIsNone(group["unavailable"])
            differences = [mean_j / 16 - 0.5, (11 - mean_j) / 16 - 0.25]
            for metric, delta, bounds in zip(("word", "four"), differences, expected(kind, seed)):
                pair = group["paired"][metric]
                self.assertAlmostEqual(pair["difference"], delta)
                self.assertEqual(len(pair["interval_95"]), 2)
                for actual, wanted in zip(pair["interval_95"], bounds):
                    self.assertAlmostEqual(actual, wanted)

    def test_build_pairing(self):
        rows = pages(10)
        after = [dict(row, spider=row["trafilatura"]) for row in reversed(rows)]
        output = self.run_cli(report(rows), dict(report(after), spider_sha256="b" * 64))
        self.assertEqual(output["comparison"], "after_minus_before")
        group = output["summary"]["article"]
        self.assertEqual(group["paired"]["word"]["difference"], 0.25)
        self.assertEqual(group["paired"]["word"]["wins"], 49)
        self.assertEqual(group["paired"]["word"]["losses"], 3)
        self.assertEqual(group["paired"]["word"]["ties"], 3)
        self.assertGreater(group["paired"]["word"]["interval_95"][0], 0)

    def test_cutoff_and_failures(self):
        for sites in (1, 9):
            rows = pages(sites)
            rows[0]["spider"] = result(status="empty")
            rows[-1]["trafilatura"] = result(status="error")
            output = self.run_cli(report(rows), code=1)
            paired = self.run_cli(report(rows), report(rows), code=1)
            self.assertEqual(paired["summary"]["mixed"]["trafilatura"]["errors"], 1)
            for group in output["summary"].values():
                self.assertEqual(group["unavailable"], "need at least 10 sites")
                for pair in group["paired"].values():
                    self.assertIsNone(pair["interval_95"])
            article, mixed = output["summary"]["article"], output["summary"]["mixed"]
            self.assertEqual(article["left"]["empty"], 1)
            self.assertEqual(mixed["right"]["errors"], 1)
            if sites == 1:
                self.assertEqual(article["paired"]["word"]["difference"], -0.5)
                self.assertEqual(mixed["paired"]["four"]["difference"], 10 / 16)

    def test_invalid_reports_and_limits(self):
        rows = pages(2)
        good = report(rows)
        self.run_cli(dict(good, summary={}), code=2)
        for change in ({"site": "other"}, {"trafilatura": result(0.75)}):
            other = deepcopy(rows)
            other[0].update(change)
            self.run_cli(good, report(other), code=2)
        with patch.object(intervals, "MAX_SITES", 1):
            self.run_cli(good, code=2)
        with patch.object(intervals, "MAX_BYTES", 1):
            self.run_cli(good, code=2)


if __name__ == "__main__":
    unittest.main()
