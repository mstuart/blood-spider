"""Synthetic checks for the follow-up. Run from the repository root."""

import io
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import article_next as run

TEXT = "one two three four"
ITEM = {"main_content": TEXT, "with": ["one"], "without": ["extra"]}


class FollowUp(unittest.TestCase):
    def setUp(self):
        self.fixtures = dict(dev=dict.fromkeys("ab", ["site1", 4, 1, 1]),
                             other={"c": ["site2", 4, 1, 1]}, replay={"d": ["site3", 4, 1, 1]})
        self.previous = dict(version="spider 0.69.0", sha256=run.digest(b"old"))
        self.sha = run.digest(b"new")
        blank = run.score.count(ITEM, "", "abstain")
        full = run.score.count(ITEM, TEXT + "\n", "ok")
        default = dict(a=full, b=blank, c=blank, d=full)
        self.prior = dict(default=default, resolve_streams=default | {"b": full},
                          trafilatura=dict.fromkeys("abcd", run.score.count(ITEM, TEXT, "ok")))
        workers = {name: SimpleNamespace(name=name) for name in run.a.READERS}

        def fake(proc, mode, order, frames):
            replies = dict.fromkeys(order, (TEXT, "ok"))
            if proc.name == "default":
                replies["c"] = "", "abstain"
            if proc.name != "trafilatura":
                replies["d"] = TEXT + "\n", "ok"
            return 100, 200, replies

        with redirect_stderr(io.StringIO()):
            changes, passes = run.a.observe(workers, dict.fromkeys("abcd"), dict.fromkeys("abcd", ITEM),
                                             default, self.prior["trafilatura"], run_pass=fake)
        self.report = dict(identity=run.identity(self.previous, self.sha), cpu=1, system="Linux-test",
                           changes=changes, passes=passes)

    def test_matching_modes_and_peer(self):
        result = run.summarize(self.report, self.fixtures, self.prior, self.previous, self.sha)
        pooled = result["pooled"]
        self.assertEqual((pooled["pages"], pooled["sites"]), (4, 3))
        self.assertEqual(pooled["readers"]["default"]["statuses"], dict(ok=3, abstain=1))
        self.assertEqual(result["timing"]["workers"]["trafilatura"]["retained_pss_kib"], 200)
        for name in run.a.s.MODES:
            delta = pooled["paired"][f"{name}_minus_previous_{name}"]
            self.assertEqual((delta["changed_hash"], delta["changed_status"], delta["changed_counts"]), (2, 1, 1))
            for metric in ("word", "four"):
                self.assertEqual(delta[metric], dict(wins=1, ties=3, losses=0, difference=0.25))
        dev = result["groups"]["dev"]["paired"]
        self.assertEqual(dev["default_minus_previous_default"]["interval_95"]["word"], [0.5, 0.5])
        self.assertEqual(dev["resolve_streams_minus_previous_resolve_streams"]["changed_hash"], 0)
        self.assertEqual(pooled["paired"]["default_minus_trafilatura"]["four"]["losses"], 1)
        self.assertEqual(pooled["paired"]["trafilatura_minus_previous_trafilatura"]["changed_hash"], 0)

    def test_reject_wrong_pin_and_output_drift(self):
        with self.assertRaisesRegex(ValueError, "build"):
            run.summarize(self.report, self.fixtures, self.prior, self.previous, run.digest(b"other"))
        self.report["passes"][-1][0][-1] = run.digest(b"drift")
        with self.assertRaisesRegex(ValueError, "output drift"):
            run.summarize(self.report, self.fixtures, self.prior, self.previous, self.sha)


if __name__ == "__main__":
    unittest.main()
