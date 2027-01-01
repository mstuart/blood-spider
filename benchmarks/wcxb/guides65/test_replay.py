"""Regression checks on synthetic scores only. Run from the repository root."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay


def row(text, status="ok"):
    item = {"main_content": "One two three four", "with": ["One"], "without": ["other"]}
    return replay.score.count(item, text, status)


class CheckReplay(unittest.TestCase):
    def test_changes_distinguish_hash_only_ties_and_losses(self):
        good = row("One two three four")
        changed = row("One two three four\n")
        bad = row("One two other")
        missing = row("", "abstain")
        changes = replay.changes(dict(ids=list("abcd"), rows=dict(
            previous=[good, good, good, missing], candidate=[good, changed, bad, good])))
        self.assertEqual({k: v["outcome"] for k, v in changes.items()}, {"b":"tie", "c":"loss", "d":"gain"})
        self.assertEqual(changes["c"]["extra_delta"], 1)
        self.assertEqual(changes["d"]["matched_delta"], 4)

    def test_inconsistent_hash(self):
        good = row("One two three four")
        with self.assertRaisesRegex(ValueError, "different counts"):
            replay.changes(dict(ids=["a"], rows=dict(previous=[good], candidate=[[0, *good[1:]]])))

    def test_reference_and_abstention(self):
        good = row("One two three four")
        fixture = [4, 1, 1]
        replay.validate_row(row("", "abstain"), fixture, good)
        with self.assertRaisesRegex(ValueError, "reference drift"):
            replay.validate_row(good, [5, 1, 1], good)
        with self.assertRaisesRegex(ValueError, "nonempty failure"):
            replay.validate_row(row("One", "abstain"), fixture, good)

    def test_alternating_workers(self):
        ids = list("abcd")
        passes = []
        for i, (order, pair) in enumerate(replay.schedule(ids)):
            self.assertCountEqual(order, ids)
            self.assertEqual(pair[0], "candidate" if i % 2 else "previous")
            passes.append([[name, 100 if name == "candidate" else 200, 10] for name in pair])
        group = dict(ids=ids, passes=passes)
        self.assertEqual(replay.efficiency(group)["paired_candidate_over_previous_ns"], 0.5)
        passes[0].reverse()
        with self.assertRaisesRegex(ValueError, "measurement"):
            replay.efficiency(group)


if __name__ == "__main__":
    unittest.main()
