"""Regression checks on synthetic scores only. Run from the repository root."""

import argparse
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay


def row(text, status="ok"):
    item = {"main_content": "One two three four", "with": ["One"], "without": ["other"]}
    return replay.score.count(item, text, status)


class CheckReplay(unittest.TestCase):
    def test_pair_selector_preserves_original_default(self):
        parser = argparse.ArgumentParser()
        replay.add_pair_argument(parser)
        self.assertEqual(parser.parse_args([]).pair, "64-65")
        pair = parser.parse_args(["--pair", "65-66"]).pair
        self.assertEqual(replay.PAIRS[pair], {"previous": "spider 0.65.0", "candidate": "spider 0.66.0"})

    def test_selected_pair_controls_measurement_and_verification(self):
        paths = {"previous": "old", "candidate": "new"}
        versions = replay.PAIRS["65-66"]
        binaries = {paths[k]: dict(version=v, sha256=replay.digest(k.encode())) for k, v in versions.items()}
        with (patch.object(replay.score.articles, "binary_info", side_effect=binaries.get),
              patch.object(replay.os, "sched_getaffinity", return_value={1}, create=True),
              patch.object(replay.platform, "system", return_value="Linux"),
              patch.object(replay, "SPLITS", ())):
            measured = replay.measure(None, paths, {}, versions)
            self.assertEqual(replay.summarize(measured, {}, versions)["groups"], {})
            with self.assertRaisesRegex(ValueError, "wrong releases"):
                replay.measure(None, paths, {})
            with self.assertRaisesRegex(ValueError, "wrong build"):
                replay.summarize(measured, {})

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
