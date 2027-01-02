"""Cross-check the release deltas and timing evidence using only saved observations."""

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path.insert(0, str(BENCH))
from reader_snapshots import snapshot, verify_replay
from time_reader import runner


class ReplayTests(unittest.TestCase):
    def test_reviewed_change(self):
        old, new = snapshot("0.70"), snapshot("boundaries")
        for key in ("articles", "readability"):
            self.assertEqual(new[key], old[key])
        a, b = old["snippets"], new["snippets"]
        for key in ("pages", "non_ok", "status_sha256", "resolved"):
            self.assertEqual(a[key], b[key])
        self.assertTrue(all(r in b["changes"] for r in a["changes"]))
        changes = [r for r in b["changes"] if r not in a["changes"]]
        self.assertEqual(len(changes), 2)
        for row in changes:
            self.assertEqual(row["before"], [3, 1, 0, 2])
            self.assertEqual(row["after"], [3, 0, 0, 3])
        self.assertEqual(b["scores"]["fp"], a["scores"]["fp"] - 2)
        self.assertEqual(b["scores"]["tn"], a["scores"]["tn"] + 2)
        for key in ("tp", "fn", "empty", "errors"):
            self.assertEqual(a["scores"][key], b["scores"][key])
        tp, fp, fn = (b["scores"][key] for key in ("tp", "fp", "fn"))
        self.assertEqual(b["scores"]["f1"], round(2 * tp / (2 * tp + fp + fn), 10))

    def test_layout_replay(self):
        old, new = snapshot("boundaries"), snapshot()
        for key in ("articles", "snippets"):
            self.assertEqual(old[key], new[key])
        a, b = old["readability"], new["readability"]
        for key in ("pages", "non_ok", "status_sha256", "resolved"):
            self.assertEqual(a[key], b[key])
        self.assertEqual([r["index"] for r in b["changes"]], [56, 57])
        self.assertEqual(len({r["output_sha256"] for r in b["changes"]}), 1)
        for row in b["changes"]:
            self.assertEqual(row["before"], [2826, 3, 10, 0])
            self.assertEqual(row["after"], [2836, 0, 0, 1])
        self.assertEqual(b["scores"]["exact"], a["scores"]["exact"] + 2)
        self.assertGreater(b["scores"]["f1"], a["scores"]["f1"])
        for key in ("empty", "errors"):
            self.assertEqual(a["scores"][key], b["scores"][key])

    def test_timer_checks_the_full_report(self):
        for name, build in (("0.70", "base"), ("boundaries", "combined")):
            binary = json.loads((HERE / (build + ".json")).read_bytes())["build"]["spider"]
            info = {"version": "spider 0.70.0", "sha256": binary}
            replay = dict(snapshot(name), executable=info)
            verify_replay(replay, info)
            with self.assertRaisesRegex(ValueError, "binaries differ"):
                verify_replay(replay, dict(info, sha256="f" * 64))
            replay["snippets"]["non_ok"] += 1
            with self.assertRaisesRegex(ValueError, "reviewed snapshots"):
                verify_replay(replay, info)
            with self.assertRaisesRegex(ValueError, "binaries differ"):
                verify_replay(snapshot(name), info)

    def test_timed_outputs(self):
        timing = json.loads((HERE / "timed.json").read_bytes())
        build = json.loads((HERE / "combined.json").read_bytes())["build"]
        self.assertEqual(timing["spider"]["sha256"], build["spider"])
        quality = json.loads((BENCH / "quality/results.json").read_bytes())["articles"]
        reference = quality["live"][runner.ARTICLE]
        self.assertEqual(reference["output_sha256"], snapshot()["articles"]["output_sha256"])
        reference.update(timing["spider"])
        runner.verify(timing, quality)
        timing["measured"][0]["output_sha256"][runner.ARTICLE] = "0" * 64
        with self.assertRaisesRegex(ValueError, "bad sample"):
            runner.verify(timing, quality)


if __name__ == "__main__":
    unittest.main()
