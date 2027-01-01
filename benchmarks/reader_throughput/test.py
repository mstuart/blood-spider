"""Synthetic checks of selection, missing results, timing, pairing and validation."""

import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure
import protocol as p


class ReaderComparison(unittest.TestCase):
    def test_interpret(self):
        spider = SimpleNamespace(ok=False, value=None, error="limit")
        self.assertEqual(measure.interpret("spider", spider), ("", "error"))
        self.assertEqual(measure.interpret("trafilatura", None), ("", "none"))
        self.assertEqual(measure.interpret("trafilatura", " \n"), (" \n", "empty"))
        spider.value = "broken"
        with self.assertRaises(ValueError):
            measure.interpret("spider", spider)
        with self.assertRaises(ValueError):
            measure.interpret("trafilatura", False)
        with self.assertRaises(ValueError):
            measure.timed("trafilatura", str, ["a"], {"a": ("new", "")}, {"a": ("old", "ok")})
        with self.assertRaises(ValueError):
            p.unique([("a", 1), ("a", 2)])

    def test_frame_limits(self):
        for size in [0, 4194305, True]:
            with patch.object(p, "FRAME_PIN", p.fingerprint([size])), self.assertRaises(ValueError):
                p.sample({"a": []}, [size], True)

    def test_reports(self):
        sizes = list(range(1, 389))
        cohort = {str(i).zfill(3): ["site", "html", "gold"] for i in sizes}
        empty = [0, 0, 0, "none", p.digest("")]
        good = [4, 4, 1, "ok", p.digest("a b c d")]
        prior = dict.fromkeys(cohort, {"words": 4, "trafilatura_md": good})
        with (patch.object(p, "FRAME_PIN", p.fingerprint(sizes)),
              patch.object(p, "inputs", return_value=(cohort, prior, set(), "synthetic"))):
            keys = p.sample(cohort, sizes, False)
            self.assertEqual(sorted((int(k) - 1) // 4 for k in keys), list(range(97)))
            self.assertEqual(keys[:4], p.sample(cohort, sizes, True))
            rows = {k: {"spider": good, "trafilatura": good} for k in keys}
            rows[keys[1]]["trafilatura"] = empty
            startup = {n: [100, p.commitment(keys[:1], rows, n)] for n in p.READERS}
            rounds = []
            for i in range(6):
                order = p.page_order(keys, i + 1)
                pair = [[n, t, p.commitment(order, rows, n)]
                        for n, t in zip(p.READERS, [10, 30], strict=True)]
                rounds.append(pair if i % 2 == 0 else pair[::-1])
            env = dict(python="3.12.1", platform="test", spider="spider 1.0.0",
                       binary_sha256=p.digest("cli"), client_sha256=p.digest("binding"))
            data = dict(environment=env, rows=rows, frame_bytes=sizes, startup=startup, rounds=rounds)
            summary = data["summary"] = p.summarize(data, False)
            p.verify(data, False)
            self.assertEqual(summary["trafilatura"]["word_f1"], 96 / 97)
            self.assertEqual(summary["trafilatura"]["statuses"]["none"], 1)
            self.assertEqual(summary["paired_median_trafilatura_ns_over_spider_ns"], 3)
            self.assertEqual(summary["spider_faster_rounds"], 6)
            self.assertEqual(summary["spider"]["median_pages_s"], 9.7e9)
            whole = p.sample(cohort, sizes, False, True)
            self.assertEqual(len(whole), 388)
            self.assertEqual(whole, p.page_order(cohort, 0))
            with self.assertRaises(ValueError):
                p.sample(cohort, sizes, True, True)
            with self.assertRaises(ValueError):
                p.check_reader(data, False, True)
            wrong = copy.deepcopy(data)
            wrong["environment"]["all_known"] = True
            with self.assertRaises(ValueError):
                p.verify(wrong, False)
            for value in (False, 1, "true", None):
                wrong["environment"]["all_known"] = value
                with self.assertRaises(ValueError):
                    p.verify(wrong, False)
            p.check_reader(data, False)
            with self.assertRaises(ValueError):
                p.check_reader(data, True)
            article = copy.deepcopy(data)
            article["environment"].update(prose=True, large_file=True)
            article["summary"] = p.summarize(article, False)
            p.verify(article, False)
            p.check_reader(article, True)
            with self.assertRaises(ValueError):
                p.check_reader(article, False)
            for value in (False, 1, "true", None):
                article["environment"]["prose"] = value
                article["summary"] = p.summarize(article, False)
                with self.assertRaises(ValueError):
                    p.verify(article, False)
            large = copy.deepcopy(data)
            large["environment"]["large_file"] = True
            large["summary"] = p.summarize(large, False)
            p.verify(large, False)
            self.assertNotEqual(summary["observations_sha256"], large["summary"]["observations_sha256"])
            for value in (False, 1, "true", None):
                large["environment"]["large_file"] = value
                large["summary"] = p.summarize(large, False)
                with self.assertRaises(ValueError):
                    p.verify(large, False)
            for mutate in (
                lambda d: d["rounds"].pop(),
                lambda d: d["rounds"][0].reverse(),
                lambda d: d["rounds"][1][0].__setitem__(1, False),
                lambda d: d["rounds"][2][0].__setitem__(2, p.digest("wrong")),
                lambda d: d["frame_bytes"].reverse(),
                lambda d: d["rows"].pop(keys[0]),
                lambda d: d["rows"][keys[1]]["trafilatura"].__setitem__(0, 1),
                lambda d: d["rows"][keys[0]]["spider"].__setitem__(1, 5),
                lambda d: d["summary"]["spider"].update(word_f1=0),
                lambda d: d["startup"]["spider"].__setitem__(0, 50),
            ):
                broken = copy.deepcopy(data)
                mutate(broken)
                with self.assertRaises(ValueError):
                    p.verify(broken, False)
            with self.assertRaises(ValueError):
                p.verify(data, True)


if __name__ == "__main__":
    unittest.main()
