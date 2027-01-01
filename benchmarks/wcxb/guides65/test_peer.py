"""Synthetic checks for the two-worker comparison."""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import peer


class PeerTest(unittest.TestCase):
    def test_batch_newline_normalization_only_affects_nonempty_spider_text(self):
        self.assertEqual(peer.normalized("spider", "body", "ok"), ("body\n", "ok"))
        self.assertEqual(peer.normalized("trafilatura", "body", "ok"), ("body", "ok"))
        for status in ["error", "abstain"]:
            self.assertEqual(peer.normalized("spider", "", status), ("", status))

    def test_balanced_schedule_and_metrics(self):
        ids = ["a", "b"]
        passes, first = [], []
        for keys, pair in peer.pair_order(ids):
            self.assertCountEqual(keys, ids)
            first.append(pair[0])
            passes.append([[name, 10 if name == "spider" else 30, 500] for name in pair])
        self.assertEqual(first, ["trafilatura", "spider"] * 2)
        metrics = peer.metrics(ids, passes)
        self.assertEqual(metrics["median_paired_trafilatura_over_spider_ns"], 3)
        self.assertEqual(metrics["workers"]["trafilatura"]["retained_pss_kib"], 500)
        self.assertEqual(metrics["spider_faster_rounds"], 4)
        with self.assertRaises(ValueError):
            peer.metrics(ids, passes[:-1])
        passes[0].reverse()
        with self.assertRaisesRegex(ValueError, "measurement"):
            peer.metrics(ids, passes)

    def test_warmup_and_timed_results_must_match(self):
        runs = [(100, 500, {"a": ("body", "ok")}), (100, 500, {"a": ("", "error")})]
        with (patch.object(peer.batch.eff, "worker", MagicMock()),
              patch.object(peer.batch, "run_pass", side_effect=runs)):
            with self.assertRaisesRegex(ValueError, "warm-up"):
                peer.run_peer({"a": b"input"}, ["a"])

    def test_mixed_results_retain_order_and_count_failures(self):
        item = {"main_content": "One two three four", "with": ["One"], "without": ["five"]}
        pages = [(k, item, b"input") for k in "abc"]
        outputs = {"c": ("", "error"), "b": ("", "abstain"), "a": (item["main_content"], "ok")}
        with (patch("builtins.print"),
              patch.object(peer.replay, "isolated", return_value=(100, 200, outputs)),
              patch.object(peer, "run_peer", return_value=(500, 600, outputs))):
            group = peer.measure_group(None, pages, "synthetic")
        self.assertEqual(group["ids"], list("abc"))
        rows = group["rows"]["trafilatura"]
        self.assertEqual([r[-2] for r in rows], ["ok", "abstain", "error"])
        summary = peer.score.summary(rows, [[1, 1]] * 3)
        self.assertEqual(summary["word"]["f1"], 1 / 3)
        self.assertEqual((summary["empty"], summary["errors"], summary["abstentions"]), (2, 1, 1))


if __name__ == "__main__":
    unittest.main()
