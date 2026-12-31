"""Check ordering, matched comparisons and offline rejection without starting Spider."""

from collections import Counter
from copy import deepcopy
from itertools import permutations
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test import trial
import paired as p

DIGESTS = {"before": "a" * 64, "after": "b" * 64}


def synthetic(profile):
    origin = "http://127.0.0.1:8123"
    expected = p.s.reference.expected(origin, p.s.PROFILES[profile][0])[0]
    rows = []
    for i, variant in p.plan(profile):
        build, case = p.CASES[variant]
        row = trial(profile, expected, i, "plain", case)
        row.update(variant=variant, binary_sha256=DIGESTS[build])
        if variant == "after":
            row["cpu_us"] = 1000 if i < 8 else 4000
            row["child_ns"] += 10_000_000
        elif variant == "before":
            row["cpu_us"] = 2000 if i < 4 else 4000
            row["elapsed_ns"] *= 2
        rows.append(row)
    return dict(origin=origin, fixture=list(p.s.fingerprint(*p.s.PROFILES[profile])),
                rows=rows, summary=p.summary(rows))


class CheckPairs(unittest.TestCase):
    def test_orders(self):
        for profile in p.s.PROFILES:
            plan = list(p.plan(profile))
            orders = [tuple(name for r, name in plan if r == i) for i in range(p.ROUNDS)]
            self.assertEqual(len(plan), 36)
            self.assertEqual(Counter(orders), Counter({order: 2 for order in permutations(p.CASES)}))
            self.assertEqual(set(orders[:6]), set(orders[6:]))

    def test_matched_rounds(self):
        group = synthetic("sparse")
        self.assertEqual(p.verify_group("sparse", group, DIGESTS), 36)
        result = group["summary"]
        self.assertEqual(result["rounds_without_quota_events"], 6)
        self.assertEqual(result["after"]["quota_hits"], 6)
        self.assertEqual(result["after"]["service_ms"], 576)
        pair = result["after_over_before"]
        # The ratio of the medians is 1/4. The paired median is 1/2.
        self.assertEqual(pair["cpu_ms"], {"ratio": .5, "lower": 8, "equal": 4})
        self.assertEqual(pair["elapsed_ms"]["ratio"], .5)
        self.assertEqual(pair["rss_kib"]["equal"], 12)
        self.assertEqual(pair["child_ms"]["lower"], 0)
        self.assertEqual(result["after"]["child_ms"], 115)
        self.assertEqual(result["fixed"]["child_ms"], 105)
        for row in group["rows"]:
            row["quota_hits"] = None
        result = p.summary(group["rows"])
        self.assertIsNone(result["fixed"]["quota_hits"])
        self.assertIsNone(result["rounds_without_quota_events"])

    def test_reject_bad_trials(self):
        original = synthetic("uniform")
        for changes in [
            {"variant": "unknown"}, {"binary_sha256": "c" * 64}, {"case": "other"},
            {"round": True}, {"requests": 5}, {"rows": 0}, {"connections": 1},
            {"block": "monitored"}, {"samples": [[1, 2, 3]]}, {"quota_hits": -1},
            {"child_ns": 1}, {"child_ns": 3_000_000}, {"rss_kib": 0}, {"cpu_us": False},
            {"spans_ns": []}, {"output_sha256": "f" * 64}, {"extra": 1},
        ]:
            with self.subTest(changes=changes):
                group = deepcopy(original)
                group["rows"][0].update(changes)
                with self.assertRaises(ValueError):
                    p.verify_group("uniform", group, DIGESTS)
        for edit in ["swapped", "missing", "fixture", "ratio", "boundary", "origin"]:
            with self.subTest(edit=edit):
                group = deepcopy(original)
                rows = group["rows"]
                if edit == "swapped":
                    rows[0], rows[1] = rows[1], rows[0]
                elif edit == "missing":
                    rows.pop()
                elif edit == "fixture":
                    group["fixture"][0] += 1
                elif edit == "ratio":
                    group["summary"]["after_over_before"]["cpu_ms"]["ratio"] = 1
                elif edit == "boundary":
                    spans = next(row["spans_ns"] for row in rows if row["variant"] == "fixed")
                    spans[15], spans[16] = spans[16], spans[15]
                else:
                    group["origin"] = "http://example.test:8123"
                with self.assertRaises(ValueError):
                    p.verify_group("uniform", group, DIGESTS)

    def test_report_roundtrip(self):
        with patch.dict(p.s.PROFILES, small=(17, 0), medium=(17, 32)):
            report = dict(config=p.config(), python="3.12", linux="6", machine="x86_64",
                          versions=dict.fromkeys(DIGESTS, "spider 0.34.0"), sha256=DIGESTS,
                          groups={profile: synthetic(profile) for profile in p.s.PROFILES})
            self.assertEqual(p.verify(json.loads(p.canonical(report))), 144)
            for edit in ["seed", "sources", "build", "coverage"]:
                invalid = deepcopy(report)
                if edit == "seed":
                    invalid["config"]["seed"] += 1
                elif edit == "sources":
                    invalid["config"]["sources"]["clock"] = "c" * 64
                elif edit == "build":
                    invalid["sha256"]["before"] = DIGESTS["after"]
                else:
                    del invalid["groups"]["small"]
                with self.assertRaises(ValueError):
                    p.verify(invalid)


if __name__ == "__main__":
    unittest.main()
