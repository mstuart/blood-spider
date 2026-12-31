"""Offline checks for paired comparisons of region development reports."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_development as compare
import development as dev

TEXT = "a b c d e"
OK = dev.ex.counts(TEXT.split(), TEXT, "ok")
TIMEOUT = dev.ex.counts([], "", "timeout")
COHORT = {
    k: [site, "", "", "", "", 5, "en", style, ""]
    for k, site, style in (("x", "a", "Normal"), ("y", "a", "Normal"), ("z", "b", "Conversational"))
}
PRIOR = {k: {"candidate": OK, "trafilatura": OK} for k in COHORT}


def invoke(before, after):
    output = io.StringIO()
    argv = ["compare_development.py", str(before), str(after)]
    with patch.object(sys, "argv", argv), redirect_stdout(output):
        compare.main()
    return json.loads(output.getvalue())


class Comparison(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.before, self.after = (Path(tmp.name) / name for name in ("before", "after"))
        self.save(self.before, {"x": TIMEOUT, "y": TIMEOUT})
        self.save(self.after, {"y": dev.ex.counts(TEXT.split(), TEXT.upper(), "ok"), "z": TIMEOUT})
        self.enterContext(patch.object(dev, "baseline", return_value=({"retained": COHORT}, PRIOR)))

    def save(self, path, changes):
        report = dev.report("spider 0.37.0", dev.digest(path.name), changes, PRIOR, COHORT)
        path.write_text(json.dumps(report))

    def test_reverted_page_and_site_weighting(self):
        result = invoke(self.before, self.after)
        self.assertEqual(result["changed_pages"], 3)
        self.assertEqual(result["new_failures"], {"z": "timeout"})
        self.assertEqual(list(result["regressions"]), ["z"])
        for metric, hits in (("word", 5), ("four", 2)):
            self.assertEqual(
                result[metric],
                {"site_difference": 0, "page_difference": 1 / 3, "better": 2, "worse": 1, "tied": 0},
            )
            self.assertEqual(result["by_style"]["Normal"][metric]["site_difference"], 1)
            self.assertEqual(result[metric + "_hits"]["gained"], hits * 2)
            self.assertEqual(result[metric + "_hits"]["lost"], hits)

    def test_fewer_matches_despite_better_scores(self):
        self.save(self.before, {"x": dev.ex.counts(TEXT.split(), TEXT + " extra" * 10, "ok")})
        self.save(self.after, {"x": dev.ex.counts(TEXT.split(), "a b c d", "ok")})
        result = invoke(self.before, self.after)
        self.assertEqual(result["changed_outputs"], 1)
        for metric in dev.METRICS:
            self.assertGreater(result["regressions"]["x"][metric], 0)
            self.assertEqual(result["regressions"]["x"][metric + "_hits"], -1)

    def test_new_failure_can_tie(self):
        self.save(self.before, {"z": dev.ex.counts(TEXT.split(), "other", "ok")})
        self.save(self.after, {"z": TIMEOUT})
        result = invoke(self.before, self.after)
        self.assertEqual(result["new_failures"], {"z": "timeout"})
        self.assertEqual(result["regressions"], {})
        self.assertEqual(result["word"]["tied"], 3)

    def test_both_reports_revalidated(self):
        for path in (self.before, self.after):
            original = path.read_text()
            for field in ("first_sha256", "rows_sha256", "summary"):
                with (
                    self.subTest(path=path, field=field),
                    self.assertRaisesRegex(ValueError, "report drift"),
                ):
                    path.write_text(json.dumps(json.loads(original) | {field: "incorrect"}))
                    invoke(self.before, self.after)
            path.write_text(original)

    def test_conflicting_counts_on_identical_output(self):
        row = dev.ex.counts(TEXT.split(), "a b c", "ok")
        self.save(self.before, {"x": row})
        self.save(self.after, {"x": [3, 2, *row[2:]]})
        with self.assertRaisesRegex(ValueError, "different counts"):
            invoke(self.before, self.after)


class SavedReports(unittest.TestCase):
    def test_prototype_to_layouts(self):
        result = invoke(dev.HERE / "prototype.json", dev.HERE / "layouts.json")
        self.assertEqual((result["pages"], result["sites"]), (5593, 4611))
        self.assertEqual(result["changed_outputs"], 8)
        self.assertEqual(len(result["regressions"]), 6)
        self.assertEqual(result["new_failures"], {})
        for metric, gained in (("word", 736), ("four", 746)):
            self.assertEqual(result[metric]["better"], 2)
            self.assertEqual(result[metric]["worse"], 6)
            self.assertEqual(result[metric + "_hits"]["gained"], gained)
            self.assertEqual(result[metric + "_hits"]["lost"], 0)


if __name__ == "__main__":
    unittest.main()
