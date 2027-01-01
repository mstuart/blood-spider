"""Check lease accounting, pair order, and offline verification without a network."""

from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run


class BenchmarkTests(unittest.TestCase):
    def test_order(self):
        trials = list(run.schedule())
        for jobs in run.JOBS:
            first = [case for _, width, case in trials[::2] if width == jobs]
            self.assertEqual(first.count("before"), run.PAIRS // 2)
            self.assertEqual(first.count("after"), run.PAIRS // 2)
            self.assertEqual(sum(width == jobs for _, width, _ in trials[::4]), run.PAIRS // 2)
        for i in range(0, len(trials), 2):
            a, b = trials[i:i + 2]
            self.assertEqual(a[:2], b[:2])
            self.assertEqual({a[2], b[2]}, set(run.CASES))

    def test_request_boundaries(self):
        requests = [("/robots.txt", 1), ("/p0002", 3), ("/p0001", 5),
                    ("/robots.txt", 10), ("/p0003", 12), ("/p0004", 15)]
        self.assertEqual(run.check_requests(requests, 4, 2), 9)
        for invalid in (requests[:-1], requests + requests[:1], requests[:-1] + requests[4:5]):
            with self.assertRaises(ValueError):
                run.check_requests(invalid, 4, 2)
        requests[1], requests[4] = requests[4], requests[1]
        with self.assertRaises(ValueError):
            run.check_requests(requests, 4, 2)

    @patch.object(run, "PAGES", 32)
    def test_report(self):
        origin = "https://127.0.0.1:12345"
        digest = sha256(b"".join(run.expected_export(origin, 32))).hexdigest()

        def sample(pair, jobs, case):
            old = case == "before"
            row = dict(pair=pair, jobs=jobs, case=case, tls_accepts=32 if old else jobs,
                       robots=32 // jobs, succeeded=32, export_sha256=digest)
            if pair:
                row.update(wall_ns=2000000 if old else 1000000,
                           robots_to_last_get_ns=500000, user_us=400, system_us=100)
            else:
                row["helper_starts"] = 32 // jobs if old else 1
            return row

        preflight = [sample(0, j, c) for j in run.JOBS for c in run.CASES]
        trials = [sample(*entry) for entry in run.schedule()]
        summary = run.summarize(trials)
        self.assertEqual(summary["4"]["wall_ms"]["paired_before_over_after"], 2)
        self.assertEqual(summary["16"]["cpu_ms"]["after_wins"], 0)
        report = dict(config=run.config(), origin=origin, preflight=preflight, trials=trials,
                      binaries_sha256=dict(before="ab" * 32, after="cd" * 32, pool="ef" * 32),
                      summary=summary)
        run.verify(report)
        sources = report["config"]["sources"]
        for name, digest in run.SOURCES_041.items():
            with self.subTest(name=name), patch.dict(sources, {name: digest}):
                with self.assertRaisesRegex(ValueError, "protocol"):
                    run.verify(report)
        with patch.dict(sources, run.SOURCES_041):
            # A new report cannot claim the old pair of sources.
            with self.assertRaisesRegex(ValueError, "protocol"):
                run.verify(report, sha256(json.dumps(report).encode()).hexdigest())
        for obj, field, value in ((preflight[1], "helper_starts", 2), (trials[0], "pair", 2),
                                  (trials[0], "export_sha256", ""), (trials[0], "tls_accepts", 0),
                                  (trials[0], "wall_ns", 1), (summary["4"]["cpu_ms"], "after_wins", 5)):
            with self.subTest(field=field), patch.dict(obj, {field: value}), self.assertRaises(ValueError):
                run.verify(report)

    def test_published_report(self):
        raw = Path(__file__).with_name("results.json").read_bytes()
        report = json.loads(raw)
        digest = sha256(raw).hexdigest()
        self.assertEqual(digest, run.REPORT_041)
        run.verify(report, digest)
        for name in report["config"]["sources"]:
            with self.subTest(name=name), patch.dict(report["config"]["sources"], {name: "ab" * 32}):
                with self.assertRaisesRegex(ValueError, "protocol"):
                    run.verify(report, digest)


if __name__ == "__main__":
    unittest.main()
