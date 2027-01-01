"""Check the WCXB native worker comparison without the corpus or binaries."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import go_peer as g


class GoPeerTests(unittest.TestCase):
    def test_fresh_reference_can_use_a_different_build(self):
        custom = Path("local-results.json")
        spider = {"version": "spider 0.65.0", "sha256": "a" * 64}
        raw = json.dumps({"spider": spider, "summary": {}}).encode()
        with (patch.object(Path, "read_bytes", return_value=raw),
              patch.object(g.batch, "summarize", return_value={})):
            self.assertEqual(g.reference(custom)["spider"], spider)
            with self.assertRaisesRegex(ValueError, "archived reference changed"):
                g.reference(g.REFERENCE)

    def test_plain_text_and_status(self):
        raw = b'{"ok":true,"article":{"title":"ignored","text":"Body"}}\n'
        self.assertEqual(g.normalized("article", g.batch.decode("article", raw)), ("Body\n", "ok"))
        raw = b'{"ok":true,"text":"Body"}\n'
        self.assertEqual(g.normalized("go", g.batch.decode("go", raw)), ("Body", "ok"))
        for name in g.NAMES:
            for status in ("abstain", "error"):
                self.assertEqual(g.normalized(name, ("", status)), ("", status))
        with self.assertRaises(ValueError):
            g.batch.decode("go", b'{"ok":true,"markdown":"Body"}\n')

    def test_abstentions_and_errors_count(self):
        item = {"main_content": "One two three four", "with": ["One"], "without": ["promo"]}
        rows = [g.score.count(item, text, status) for text, status in
                [(item["main_content"], "ok"), ("", "abstain"), ("", "error")]]
        scores = g.score.summary(rows, [[1, 1]] * 3)
        self.assertEqual(scores["word"]["f1"], 1 / 3)
        self.assertEqual(scores["four"]["f1"], 0.5)
        self.assertEqual((scores["empty"], scores["errors"], scores["abstentions"]), (2, 1, 1))

    def test_warmup_drift(self):
        warm = (10, 20, {"a": ("one", "ok")})
        changed = (10, 20, {"a": ("two", "ok")})
        with (patch.object(g.batch.eff, "worker"),
              patch.object(g.batch, "run_pass", side_effect=[warm, changed])):
            with self.assertRaisesRegex(ValueError, "warm-up drift"):
                g.isolated([], "go", ["a"], {"a": b""})

    def setUp(self):
        self.ids = ["a", "b", "c"]
        stamps = {k: ["ok", g.digest(k.encode())] for k in self.ids}
        self.rows = {n: list(stamps.values()) for n in g.NAMES}
        self.passes = []
        for keys, order in g.schedule(self.ids):
            self.assertCountEqual(keys, self.ids)
            self.passes.append([[n, 20 if n == "go" else 10, 13, g.stamp(keys, stamps)] for n in order])

    def test_four_paired_passes(self):
        self.assertEqual([pair[0][0] for pair in self.passes], ["article", "go"] * 2)
        result = g.metrics(self.ids, self.rows, self.passes)
        self.assertEqual(result["median_paired_go_over_spider_ns"], 2)
        self.assertEqual(result["spider_faster_pairs"], 4)
        self.assertEqual(result["workers"]["go"]["retained_pss_kib"], 13)

    def test_corrupt_pass(self):
        for i, value in enumerate(("go", True, 0, "0" * 64)):
            with self.subTest(index=i):
                before = self.passes[0][0][i]
                self.passes[0][0][i] = value
                with self.assertRaises(ValueError):
                    g.metrics(self.ids, self.rows, self.passes)
                self.passes[0][0][i] = before
        with self.assertRaises(ValueError):
            g.metrics(self.ids, self.rows, self.passes[:-1])


if __name__ == "__main__":
    unittest.main()
