"""Synthetic checks only. Run from the repository root with python3 -IBS."""

import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import streams as s

TEXT = "one two three four"
ITEM = dict(main_content=TEXT, **{"with": ["one"], "without": ["extra"]})


class Streams(unittest.TestCase):
    def setUp(self):
        fixture = ["site", "", "", "", 4, 1, 1]
        groups = dict(dev={"a": fixture, "b": fixture}, other={"c": fixture})
        exact = s.score.count(ITEM, TEXT + "\n", "ok")
        blank = s.score.count(ITEM, "", "abstain")
        self.baseline = dict(a=exact, b=blank, c=blank)
        self.sources = (groups, self.baseline, dict.fromkeys("abc", exact))
        self.info = s.identity(dict(version="spider 0.68.0", sha256=s.digest(b"build")))

    def report(self, drift=None):
        workers = {name: SimpleNamespace() for name in s.MODES}
        replies = []
        for i, (order, pair) in enumerate(s.schedule(self.baseline)):
            for name in pair:
                outputs = dict.fromkeys(order, ("", "abstain"))
                outputs["a"] = TEXT, "ok"
                if name == "resolve_streams":
                    outputs["b"] = TEXT, "ok"
                    outputs["c"] = "", "error"
                if drift and drift[:2] == (i, name):
                    outputs[drift[2]] = drift[3]
                replies.append((100 if name == "default" else 200, 10*i if i else 999, outputs))
        with redirect_stderr(io.StringIO()), patch.object(s.batch, "run_pass", side_effect=replies):
            changes, passes = s.observe(workers, dict.fromkeys("abc"), dict.fromkeys("abc", ITEM), self.baseline)
        self.assertEqual([w.expected_exit for w in workers.values()], [1, 1])
        return dict(identity=self.info, system="Linux-test", python="3.12.14", cpu=1, passes=passes, changes=changes)

    def test_pooled_group_scores_costs_and_cli(self):
        report = self.report()
        summary = s.summarize(report, *self.sources)
        pooled = summary["pooled"]
        self.assertEqual(set(report["changes"]), {"b", "c"})
        self.assertEqual(summary["groups"]["dev"]["readers"]["resolve_streams"]["word_f1"], 1)
        for metric in ("word", "four"):
            self.assertEqual(pooled["resolve_minus_default"][metric], dict(wins=1, ties=2, losses=0, difference=1/3))
            for name, expected in zip(("default", "resolve_streams", "archived_trafilatura"), (1/3, 2/3, 1)):
                self.assertEqual(pooled["readers"][name][metric + "_f1"], expected)
        self.assertEqual(pooled["readers"]["default"]["statuses"], dict(ok=1, abstain=2))
        self.assertEqual(pooled["readers"]["resolve_streams"]["errors"], 1)
        self.assertEqual(pooled["readers"]["resolve_streams"]["empty"], 1)
        self.assertEqual(summary["timing"]["workers"]["default"]["retained_pss_kib"], 25)
        self.assertEqual(summary["timing"]["median_paired_resolve_over_default_ns"], 2)
        saved = dict(report, summary=summary)
        with (patch.object(sys, "argv", ["streams.py", "--verify", "synthetic.json"]),
              patch.object(s, "archive", return_value=self.sources),
              patch.object(s.cohorts, "read", side_effect=lambda _: deepcopy(saved)), redirect_stdout(io.StringIO())):
            s.main()
            saved["passes"][1][0][1] += 1
            with self.assertRaisesRegex(ValueError, "summary drift"):
                s.main()

    def test_default_and_successes_are_immutable(self):
        for drift in ((0, "default", "b", ("", "error")), (0, "default", "a", (TEXT.upper(), "ok")),
                      (0, "resolve_streams", "a", (TEXT.upper(), "ok")),
                      (4, "resolve_streams", "b", ("", "abstain")), (4, "default", "b", ("", "error"))):
            with self.subTest(drift=drift), self.assertRaises(ValueError):
                self.report(drift)

    def test_reject_inconsistent_observations(self):
        report = self.report()
        for edit in (lambda d: d["changes"].update(a=d["changes"]["b"]),
                     lambda d: d["changes"]["b"].__setitem__(0, 5),
                     lambda d: d["changes"].pop("b"),
                     lambda d: d["passes"].pop(),
                     lambda d: d["passes"][1].reverse(),
                     lambda d: d["passes"][0][0].__setitem__(1, 1),
                     lambda d: d["passes"][3][0].__setitem__(2, 0),
                     lambda d: d["passes"][-1][1].__setitem__(3, s.digest(b"bad")),
                     lambda d: d["identity"].update(rounds=3)):
            changed = deepcopy(report)
            edit(changed)
            with self.assertRaises(ValueError):
                s.summarize(changed, *self.sources)


if __name__ == "__main__":
    unittest.main()
