"""Verify the saved CLI and comparison runs without launching a worker."""

import json
import sys
import unittest
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import changes
from competition import run
from focus_timing import CREDITS, LAYOUTS, PANELS, SUPPLEMENTS

LABELS = "1b7eea66da794ee1acdc0547d29ccb5e9b50076337c9010d5656d5eedec47e9a"

STUDIES = {"labels": LABELS, "supplements": SUPPLEMENTS["supplements"],
           "panels": PANELS["panels"], "layouts": LAYOUTS["layouts"], "credits": CREDITS["credits"]}


class Comparisons(unittest.TestCase):
    def test_answer_changes(self):
        directory = changes.run(HERE / "guides.json", HERE / "grids.json")
        self.assertEqual([directory[key]["summary"]["changed"]
                          for key in ("mixed_sites", "transfer", "webmainbench")], [3, 0, 1])
        restored = directory["mixed_sites"]["summary"]
        self.assertEqual((restored["matches"], restored["extras"]), (326, 72))
        self.assertEqual(directory["webmainbench"]["summary"]["four"]["worse"], 1)
        labels = changes.run(HERE / "grids.json", HERE / "labels.json")
        for key, expected in (("mixed_sites", 3), ("transfer", 1), ("webmainbench", 3)):
            totals = labels[key]["summary"]
            self.assertEqual(totals["changed"], expected)
            for metric in ("word", "four"):
                self.assertEqual(totals[metric]["tied"], totals["pages"])

    def test_list_and_header_changes(self):
        before, after = HERE / "panels.json", HERE / "layouts.json"
        articles = changes.articles(before, after)
        for mode in ("default", "resolve_streams"):
            self.assertEqual(articles["development330_" + mode]["changes"], [])
            comparison = articles["comparison295_" + mode]["changes"]
            replay = articles["replay150_" + mode]["changes"]
            self.assertEqual((len(comparison), len(replay)), (1, 2))
            rows = comparison + replay
            self.assertEqual([sum(r[k] for r in rows) for k in ("matches", "extras", "sequences")], [13, 1, 29])
            self.assertTrue(all(r["word"] > 0 and r["four"] > 0 for r in rows))
        for group in changes.run(before, after).values():
            self.assertEqual(group["changes"], [])

    def test_credit_regressions(self):
        first, current = HERE / "layouts.json", HERE / "credits.json"
        for group in changes.run(first, current).values():
            self.assertEqual(group["changes"], [])
        for group in changes.articles(first, current).values():
            self.assertEqual(group["changes"], [])

    def test_directory_and_endnote_tradeoffs(self):
        current = HERE / "panels.json"
        trial = HERE / "supplements.json"
        mixed = changes.run(trial, current)
        restored, = mixed["mixed_sites"]["changes"]
        self.assertEqual((restored["matches"], restored["extras"], restored["sequences"]), (603, 0, 600))
        self.assertEqual(mixed["transfer"]["changes"], [])
        self.assertEqual(mixed["webmainbench"]["changes"], [])
        before = changes.records(HERE / "directory.json")
        after = changes.records(current)
        for name in mixed:
            if name == "webmainbench":
                self.assertEqual(before["regions"]["rows_sha256"], after["regions"]["rows_sha256"])
            else:
                self.assertEqual(before["mixed"]["groups"][name]["changes"], after["mixed"]["groups"][name]["changes"])
        articles = changes.articles(HERE / "terms.json", current)
        for name, group in articles.items():
            if name.startswith("development330_"):
                note, = group["changes"]
                self.assertEqual((note["matches"], note["extras"], note["sequences"]), (-40, -2055, 0))
                self.assertGreater(note["word"], 0)
                self.assertGreater(note["four"], 0)
            else:
                self.assertEqual(group["changes"], [])
        self.assertEqual(changes.records(current, ("articles",))["articles"]["changes"],
                         changes.records(trial, ("articles",))["articles"]["changes"])

    def test_definition_lists(self):
        results = changes.run(HERE / "labels.json", HERE / "terms.json")
        for key, changed, words, sequences in (
            ("mixed_sites", 2, (1, 1), (0, 2)),
            ("transfer", 1, (1, 0), (1, 0)),
            ("webmainbench", 8, (6, 2), (6, 2)),
        ):
            group = results[key]["summary"]
            self.assertEqual(group["changed"], changed)
            for metric, counts in (("word", words), ("four", sequences)):
                self.assertEqual((group[metric]["better"], group[metric]["worse"]), counts)

    def test_retry_changes_are_relative_to_the_matching_default(self):
        groups = changes.articles(HERE / "menus.json", HERE / "guides.json")
        self.assertEqual(len(groups), 6)
        self.assertEqual(sum(row["summary"]["changed"] for row in groups.values()), 1)
        retry = groups["development330_resolve_streams"]
        delta, = retry["changes"]
        self.assertEqual(delta["status"], ["abstain", "ok"])
        self.assertGreater(delta["word"], 0)
        self.assertGreater(delta["four"], 0)
        self.assertEqual(groups["development330_default"]["summary"]["changed"], 0)

    def test_article_status_and_score_ties(self):
        failed = [0, 0, 10, 0, 0, 7, False, 0, 0, "error", "a"]
        good = [10, 0, 0, 7, 0, 0, True, 0, 0, "ok", "b"]
        left = {"a": good, "b": failed, "c": good}
        right = {"a": failed, "b": good, "c": [*good[:-1], "c"]}
        result = changes.article_delta(left, left, right)
        self.assertEqual(result["summary"]["changed"], 3)
        for metric in ("word", "four"):
            self.assertEqual(result["summary"][metric], {"better": 1, "worse": 1, "tied": 1})
            self.assertEqual([r[metric] for r in result["changes"]], [-1, 1, 0])
        with self.assertRaisesRegex(ValueError, "different reference"):
            changes.article_delta(left, left, {**right, "a": [0, 0, 6, *failed[3:]]})

    def test_missing_page(self):
        with self.assertRaisesRegex(ValueError, "different pages"):
            changes.compare({"x": []}, {}, {})

    def test_five_tasks(self):
        for study, digest in STUDIES.items():
            with self.subTest(study=study):
                data = json.loads((HERE / f"competition-{study}.json").read_bytes())
                self.assertEqual(data["drivers"], {
                    name + ".py": run.digest(run.HERE / (name + ".py"))
                    for name in (*run.TASKS, "batch")
                })
                row, = data["rounds"]
                self.assertEqual(row["sha256"], digest)
                run.check(row)
                self.assertEqual(run.scores(row), [1000, 4, 16, 7, 12])
                self.assertEqual(row["metadata"]["trafilatura"]["correct"], 14)
                self.assertEqual(row["tables"]["markdownify"]["passed"], 8)

    def test_link_lists(self):
        for study, digest in STUDIES.items():
            with self.subTest(study=study):
                data = json.loads((HERE / f"links-{study}.json").read_bytes())
                self.assertEqual(data["binary"], digest)
                self.assertEqual(data["driver"], run.digest(HERE.parent / "iterations/links.py"))
                self.assertEqual(data["version"], "2.20.0")
                self.assertEqual(data["total"], 100)
                self.assertEqual(data["scores"], {"scrapy": 100, "spider": 100})
                for key in ("scrapy", "spider"):
                    run.timing({"ns": data["samples_ns"][key], "median_ms": data[key + "_ms"]}, 7)

    def test_local_workers(self):
        path = HERE.parent / "local_pages/timing-labels.json"
        data = json.loads(path.read_bytes())
        self.assertEqual(data["binary"], LABELS)
        for kind in ("article", "mixed"):
            self.assertEqual(data["summary"][kind]["pages"], 32)
            for reader in ("trafilatura", "spider"):
                group = data["summary"][kind][reader]
                self.assertEqual((group["errors"], group["empty"]), (0, 0))
        for key in ("once", "persistent"):
            run.timing({"ns": data["ns"][key], "median_ms": data["median_ms"][key]}, 8)
            peaks = data["sampled_peak_pss_kib"][key]
            self.assertEqual(len(peaks), 4)
            self.assertTrue(all(type(p) is int and p > 0 for p in peaks))
            self.assertEqual(data["median_sampled_peak_mib"][key], median(peaks) / 1024)


if __name__ == "__main__":
    unittest.main()
