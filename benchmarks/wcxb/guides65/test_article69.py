"""Synthetic, offline article protocol checks. Run from the repository root."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import article69 as a

TEXT = "one two three four"
ITEM = {"main_content": TEXT, "with": ["one"], "without": ["extra"]}


class Article69(unittest.TestCase):
    def setUp(self):
        fixtures = dict(dev=dict.fromkeys("ab", ["site", 4, 1, 1]), replay={"c": ["site2", 4, 1, 1]})
        blank = a.score.count(ITEM, "", "abstain")
        partial = a.score.count(ITEM, "two one\n", "ok")
        self.exact = a.score.count(ITEM, TEXT + "\n", "ok")
        baseline = dict(a=partial, b=blank, c=blank)
        archived = dict.fromkeys("abc", a.score.count(ITEM, TEXT, "ok"))
        self.sources = fixtures, baseline, archived
        self.info = a.identity(dict(version="spider 0.69.0", sha256=a.digest(b"build")))

    def report(self, drift=None):
        workers = {k: SimpleNamespace(name=k, calls=0) for k in a.READERS}

        def fake(proc, mode, order, frames):
            name, i = proc.name, proc.calls
            proc.calls += 1
            self.assertEqual(mode, "article" if name in a.s.MODES else name)
            out = dict.fromkeys(order, (TEXT, "ok"))
            if name == "default":
                out["b"] = "", "abstain"
            out["c"] = "", "error" if name == "trafilatura" else "abstain"
            if (name, i) == drift:
                out["a"] = TEXT.upper(), "ok"
            return dict(default=10, resolve_streams=15, trafilatura=50)[name], i*10 if i else 900, out

        with redirect_stderr(io.StringIO()):
            changes, passes = a.observe(workers, dict.fromkeys("abc"), dict.fromkeys("abc", ITEM),
                                         *self.sources[1:], run_pass=fake)
        self.assertEqual([w.expected_exit for w in workers.values()], [1, 1, 0])
        return dict(identity=deepcopy(self.info), cpu=1, system="Linux-test", changes=changes, passes=passes)

    def test_all_workers_and_scores(self):
        report = self.report()
        summary = a.summarize(report, *self.sources)
        self.assertEqual(summary["changed"], dict.fromkeys(a.READERS, 1))
        self.assertEqual(report["changes"]["default"], {"a": self.exact})
        self.assertEqual(report["changes"]["resolve_streams"], {"b": self.exact})
        pooled = summary["pooled"]
        self.assertEqual(pooled["readers"]["trafilatura"]["errors"], 1)
        self.assertEqual(pooled["readers"]["default"]["empty"], 2)
        self.assertEqual(summary["groups"]["dev"]["readers"]["resolve_streams"]["four_f1"], 1)
        for metric in ("word", "four"):
            self.assertEqual(pooled["paired"]["resolve_streams_minus_default"][metric],
                             dict(wins=1, ties=2, losses=0, difference=1/3))
            self.assertEqual(pooled["paired"]["default_minus_previous"][metric]["wins"], 1)
            self.assertEqual(pooled["paired"]["default_minus_trafilatura"][metric]["losses"], 1)
            self.assertEqual(pooled["readers"]["trafilatura"][metric + "_f1"], 2/3)
        timing = summary["timing"]
        self.assertEqual(timing["paired"]["default_over_trafilatura"], dict(median_wall_ratio=0.2, faster_rounds=6))
        self.assertEqual(timing["workers"]["default"]["retained_pss_kib"], 35)
        self.assertEqual(len(set(a.ORDERS)), 6)
        for column in zip(*a.ORDERS):
            for name in a.READERS:
                self.assertEqual(column.count(name), 2)

    def test_all_replies_are_stable(self):
        for name in a.READERS:
            for i in (0, 1, 6):
                with self.subTest(name=name, i=i), self.assertRaisesRegex(ValueError, "output drift|retry changed"):
                    self.report((name, i))

    def test_reject_changes_to_success_and_invalid_observations(self):
        report = self.report()
        for edit in (lambda d: d["changes"]["resolve_streams"].update(a=self.sources[1]["a"]),
                     lambda d: d["changes"]["default"]["a"].__setitem__(0, 5),
                     lambda d: d["changes"]["trafilatura"].clear(),
                     lambda d: d["changes"]["default"].update(x=self.exact),
                     lambda d: d["identity"]["spider"].update(version="spider 0.68.0"),
                     lambda d: d["identity"]["sources"].clear(),
                     lambda d: d["passes"].pop(),
                     lambda d: d["passes"][0][1].__setitem__(1, 10),
                     lambda d: d["passes"][1].reverse(),
                     lambda d: d["passes"][2][0].__setitem__(1, True),
                     lambda d: d["passes"][3][2].__setitem__(2, 0),
                     lambda d: d["passes"][-1][2].__setitem__(3, a.digest(b"bad"))):
            changed = deepcopy(report)
            edit(changed)
            with self.assertRaises(ValueError):
                a.summarize(changed, *self.sources)

    def test_file_verification(self):
        report = self.report()
        report["summary"] = a.summarize(report, *self.sources)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            path.write_text(json.dumps(report))
            self.assertEqual(a.verify(path, self.sources), report["summary"])
            report["passes"][1][0][1] += 1
            path.write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, "summary drift"):
                a.verify(path, self.sources)
            path.write_text('{"cpu":1,"cpu":1}')
            with self.assertRaisesRegex(ValueError, "duplicate"):
                a.verify(path, self.sources)


if __name__ == "__main__":
    unittest.main()
