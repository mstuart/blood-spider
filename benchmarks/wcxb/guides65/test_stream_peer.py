"""Offline synthetic tests for paired article workers and their reference."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stream_peer as p

s = p.s
TEXT = "one two three four"
ITEM = {"main_content": TEXT, "with": ["one"], "without": ["extra"]}


class StreamPeer(unittest.TestCase):
    def setUp(self):
        fixtures = dict(group=dict.fromkeys("ab", ["site", "", "", "", 4, 1, 1]))
        self.blank = s.score.count(ITEM, "", "abstain")
        self.exact = s.score.count(ITEM, TEXT + "\n", "ok")
        self.baseline = dict.fromkeys("ab", self.blank)
        archived = dict.fromkeys("ab", s.score.count(ITEM, TEXT, "ok"))
        self.archive = (fixtures, self.baseline, archived)
        info = s.identity(dict(version="spider 0.68.0", sha256=s.digest(b"build")))
        changes = dict(a=self.exact)
        passes = []
        for i, (order, pair) in enumerate(s.schedule(self.baseline)):
            observations = []
            for name in pair:
                rows = self.baseline if name == "default" else self.baseline | changes
                checksum = s.eff.commitment(order, {k: v[-2:] for k, v in rows.items()})
                observations.append([name, 10 if i else None, 50, checksum])
            passes.append(observations)
        self.ref = dict(identity=info, system="Linux-test", cpu=1, python="3.12.14", changes=changes, passes=passes)
        self.ref["summary"] = s.summarize(self.ref, *self.archive)
        self.sources = self.reference()

    def reference(self):
        path = Mock()
        path.read_bytes.return_value = json.dumps(self.ref).encode()
        with patch.object(s, "archive", return_value=self.archive):
            return p.reference(path)

    def report(self, drift=None):
        workers = {k: SimpleNamespace() for k in s.eff.READERS}
        replies = []
        for i, (order, pair) in enumerate(s.eff.schedule(sorted(self.baseline))):
            for name in pair:
                out = dict.fromkeys(order, (TEXT, "ok"))
                if name == "spider":
                    out["b"] = "", "abstain"
                if (name, i) == drift:
                    out["a"] = TEXT.upper(), "ok"
                replies.append((100 if name == "spider" else 300, i*10 if i else 900, out))
        with patch.object(s.batch, "run_pass", side_effect=replies), redirect_stderr(io.StringIO()):
            passes = p.observe(workers, dict.fromkeys("ab"), dict.fromkeys("ab", ITEM), self.sources[2])
        self.assertEqual([w.expected_exit for w in workers.values()], [1, 0])
        return dict(identity=self.sources[0], system="Linux-test", cpu=1, passes=passes)

    def test_accuracy_timing_and_verification(self):
        report = self.report()
        summary = p.summarize(report, *self.sources)
        pooled = summary["pooled"]
        self.assertEqual(pooled["readers"]["spider"]["empty"], 1)
        for metric in ("word", "four"):
            self.assertEqual(pooled["spider_minus_trafilatura"][metric],
                             dict(wins=0, losses=1, ties=1, difference=-0.5))
        self.assertEqual(summary["timing"]["median_paired_trafilatura_ns_over_spider_ns"], 3)
        self.assertEqual(summary["timing"]["readers"]["spider"]["median_retained_pss_kib"], 25)
        saved = dict(report, summary=summary)
        argv = ["stream_peer.py", "--reference", "ref.json", "--verify", "peer.json"]
        with (patch.object(sys, "argv", argv), patch.object(p, "reference", return_value=self.sources),
              patch.object(s.cohorts, "read", side_effect=lambda _: deepcopy(saved)), redirect_stdout(io.StringIO())):
            p.main()
            saved["passes"][2][0][1] += 1
            with self.assertRaisesRegex(ValueError, "summary drift"):
                p.main()

    def test_both_workers_must_match_every_pass(self):
        for name in s.eff.READERS:
            for i in (0, 1, 4):
                with self.subTest(name=name, i=i), self.assertRaises(ValueError):
                    self.report((name, i))
            row = self.sources[2][name]["a"]
            row[0] -= 1
            with self.assertRaisesRegex(ValueError, "counts"):
                self.report()
            row[0] += 1

    def test_reject_reference_and_pass_drift(self):
        self.ref["changes"].clear()
        with self.assertRaises(ValueError):
            self.reference()
        report = self.report()
        for edit in (lambda d: d["identity"].update(reference_sha256="bad"),
                     lambda d: d["passes"].pop(),
                     lambda d: d["passes"][0].reverse(),
                     lambda d: d["passes"][2][1].__setitem__(2, 0),
                     lambda d: d["passes"][-1][0].__setitem__(3, s.digest(b"bad"))):
            changed = deepcopy(report)
            edit(changed)
            with self.assertRaises(ValueError):
                p.summarize(changed, *self.sources)


if __name__ == "__main__":
    unittest.main()
