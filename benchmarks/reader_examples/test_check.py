"""Exercise the example log comparison without running readers."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check
import paired
import article_session


class TestCheck(unittest.TestCase):
    def setUp(self):
        data = check.archive("combined")
        self.build = data["build"]
        self.samples = data["samples"]
        self.retry = next(s for s in self.samples if s["reader"] == "retry")

    def live(self):
        header = "READER_BUILD " + json.dumps(self.build)
        check.check_live([header] + ["READER_SAMPLE " + json.dumps(s) for s in self.samples])

    def test_new_build_and_timings(self):
        self.build.update(cpu=9, spider="a" * 64, python="3.12.1")
        self.retry.update(passes=[[10000000, 2000]] * 6, pages_s=9600, pss_kib=2000)
        self.samples.reverse()
        self.live()

    def test_changed_archive(self):
        with patch.object(Path, "read_bytes", return_value=b"{}"):
            with self.assertRaisesRegex(ValueError, "changed archive"):
                check.archive("combined")

    def test_changed_inputs(self):
        self.retry["inputs"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "changed inputs"):
            self.live()

    def test_consistent_abstentions(self):
        for row in self.retry["rows"].values():
            row[1:] = [0, 0, 0, "abstain"]
        self.retry.update(empty=6, word=0, four=0)
        with self.assertRaisesRegex(ValueError, "changed rows"):
            self.live()

    def test_missing_or_duplicate(self):
        self.samples.pop()
        with self.assertRaisesRegex(ValueError, "missing samples"):
            self.live()
        self.samples.append(self.samples[0])
        with self.assertRaisesRegex(ValueError, "duplicate sample"):
            self.live()

    def test_impossible_overlap(self):
        self.retry["rows"]["marsh-siblings"][2] = 0
        with self.assertRaisesRegex(ValueError, "more hits than tokens"):
            self.live()


class TestRecordedRuns(unittest.TestCase):
    def test_session_preserves_order_and_output(self):
        data = paired.load(check.HERE / "session.json")
        self.assertEqual(data["summary"], article_session.summary(data))
        for column, invalid in enumerate(("other", 0, "0" * 64)):
            sample = data["rounds"][0][0]
            original = sample[column]
            sample[column] = invalid
            with self.assertRaisesRegex(ValueError, "invalid sample"):
                article_session.summary(data)
            sample[column] = original

    def test_mixed_passes_belong_to_the_same_run(self):
        entry = paired.load(check.HERE / "paired.json")["mixed"]
        report = paired.reconstruct("mixed", entry)
        self.assertEqual(report["identity"]["binary_sha256"]["after"], check.CANDIDATE)
        entry["samples"]["transfer"].pop()
        with self.assertRaisesRegex(ValueError, "differs from the measured report"):
            paired.reconstruct("mixed", entry)


if __name__ == "__main__":
    unittest.main()
