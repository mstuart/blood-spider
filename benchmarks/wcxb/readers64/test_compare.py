"""Check the paired worker protocol without running readers or loading WCXB."""

import sys
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare


class TestReaders(unittest.TestCase):
    def test_balanced_order(self):
        ids = ["a", "b", "c"]
        warm, *passes = compare.schedule(ids)
        self.assertEqual(warm, (ids, compare.READERS))
        for order, names in passes:
            self.assertCountEqual(order, ids)
            self.assertCountEqual(names, compare.READERS)
        for column in zip(*(names for _, names in passes)):
            self.assertCountEqual(column, compare.READERS)

    def test_formats(self):
        for reader, field in (("focus", "markdown"), ("prose", "text"), ("trafilatura", "text")):
            raw = ('{"ok":true,"%s":"hello"}\n' % field).encode()
            self.assertEqual(compare.decode(reader, raw), ("hello", "ok"))
        self.assertEqual(compare.decode("article", b'{"ok":false,"article":{"text":""}}\n'), ("", "abstain"))
        self.assertEqual(compare.decode("focus", b'{"ok":false,"error":"limit"}\n'), ("", "error"))

    def test_bad_replies(self):
        for raw in (b'{"ok":false,"text":"x"}\n', b'{"ok":true,"markdown":"x"}\n',
                    b'{"ok":true,"text":"x"}', b'{"ok":true,"text":"x","text":"y"}\n'):
            with self.assertRaises(ValueError):
                compare.decode("prose", raw)

    def test_isolated_worker_must_match_paired_hash(self):
        outputs = {"page": ("words", "ok")}
        rows = {"prose": [["ok", compare.digest(b"words")]]}
        with (patch.object(compare.eff, "worker"), patch.object(compare, "engine"),
              patch.object(compare, "run_pass", return_value=(10, 45, outputs))):
            args = ({"prose": []}, {"page": b"input"}, rows)
            self.assertEqual(compare.isolated_pss(*args), {"prose": [45] * 5})
            outputs["page"] = ("different", "ok")
            with self.assertRaisesRegex(ValueError, "isolated result mismatch"):
                compare.isolated_pss(*args)

    def test_failures_stay_in_denominator(self):
        ref = {"main_content": "one two three four", "with": ["one"], "without": ["spam"]}
        rows = [compare.score.count(ref, ref["main_content"], "ok"), compare.score.count(ref, "", "error")]
        metrics = compare.score.summary(rows, [[1, 1], [1, 1]])
        self.assertEqual(metrics["word"]["f1"], 0.5)
        self.assertEqual(metrics["errors"], 1)
        self.assertEqual(metrics["four"]["precision"], 1)
        self.assertEqual(metrics["four"]["recall"], 0.5)


if __name__ == "__main__":
    unittest.main()
