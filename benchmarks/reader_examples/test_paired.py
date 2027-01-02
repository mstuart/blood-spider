"""Exercise report storage and consistency checks offline, without running readers."""

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paired


class PairedTests(unittest.TestCase):
    def test_original_format(self):
        saved = paired.load(paired.HERE / "paired.json")
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in paired.REPORTS:
                report = paired.reconstruct(name, saved[name])
                (folder / (name + ".json")).write_text(json.dumps(report))
            self.assertEqual(paired.record(folder), saved)

    def test_new_build_round_trip(self):
        # Synthetic edits test the codec only. The CLI also reruns all six scorers.
        build = "a" * 64
        reports = {name: paired.prior(name, build) for name in paired.REPORTS}
        for name in paired.WITH_CPU:
            reports[name]["cpu"] = 4
        reports["articles"]["changes"]["default"].pop("0027")
        reports["mixed"]["groups"]["mixed_sites"]["changes"]["after"].clear()
        regions = reports["regions"]
        first = paired.load(paired.BENCH / "regions/results.json")["rows"]
        sample = set(paired.efficiency.sample(first))
        rows = regions["changes"]
        reverted = next(k for k in rows if k not in sample)
        del rows[reverted]
        changed = next(k for k in rows if k in sample)
        rows[changed] = [0, 0, 0, "empty", paired.digest("")]
        reports["efficiency"]["spider_changes"][changed] = rows[changed][3:]
        regions["rows_sha256"] = "b" * 64
        regions["summary"]["readers"]["candidate"]["statuses"]["empty"] += 1

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name, report in reports.items():
                (folder / (name + ".json")).write_text(json.dumps(report))
            saved = paired.record(folder, build)
            self.assertEqual(saved["cpu"], 4)
            self.assertEqual(saved["regions"]["changes"], {changed: rows[changed], reverted: None})
            paired.check_overlap(saved)
            for name, report in reports.items():
                self.assertEqual(paired.reconstruct(name, saved[name], build, saved["cpu"]), report)
                with self.assertRaisesRegex(ValueError, "differs from the measured report"):
                    paired.reconstruct(name, dict(saved[name], summary={}), build, saved["cpu"])
            for cpu in (True, -1, 4.0, 5):
                (folder / "go.json").write_text(json.dumps(dict(reports["go"], cpu=cpu)))
                with self.assertRaisesRegex(ValueError, "CPU"):
                    paired.record(folder, build)

        saved["efficiency"]["spider_changes"].clear()
        with self.assertRaisesRegex(ValueError, "region timing drift"):
            paired.check_overlap(saved)
        saved["articles"]["changes"]["default"].pop("5111")
        with self.assertRaisesRegex(ValueError, "article replay drift"):
            paired.check_overlap(saved)


if __name__ == "__main__":
    unittest.main()
