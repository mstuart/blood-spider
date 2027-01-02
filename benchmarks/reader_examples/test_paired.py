"""Exercise report storage and consistency checks offline, without running readers."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paired
from reader_tables import markdown
from focus_timing import PANELS


class PairedTests(unittest.TestCase):
    def test_verified_json(self):
        record = paired.HERE / "panels.json"
        saved = paired.load(record)
        cmd = [sys.executable, "-IBS", paired.__file__, "--build", PANELS["panels"], "--json", "--file"]
        result = subprocess.run([*cmd, record], capture_output=True, check=True)
        report = json.loads(result.stdout)
        self.assertEqual(report["spider"], saved["spider"])
        self.assertEqual(report["summaries"], {key: saved[key]["summary"] for key in paired.REPORTS})
        self.assertEqual(set(report["mixed_intervals"]), {"mixed_sites", "transfer"})
        for name in paired.REPORTS:
            if name != "mixed":
                self.assertIn(f"Verified {name}".encode(), result.stderr)

        # Render the same verified data in both formats. Check that each
        # article has one vote even on the separately timed replay subset.
        table = subprocess.run([*cmd[:5], "--markdown", "--file", record], capture_output=True, check=True)
        self.assertEqual(table.stdout.decode().rstrip(), markdown(report))
        self.assertIn(b"Verified efficiency", table.stderr)
        self.assertIn(b"0.94655 / 0.95752", table.stdout)
        self.assertIn(b"46 / 56 / 0", table.stdout)
        self.assertIn(b"5,593 WebMainBench pages", table.stdout)
        self.assertIn(b"3 / 0 | 0 / 0", table.stdout)
        # Errors and timeouts must remain visible when nonzero.
        region = report["summaries"]["regions"]["readers"]["candidate"]
        region["statuses"].update(error=2, timeout=1)
        row = next(line for line in markdown(report).splitlines() if "5,593 WebMainBench" in line)
        self.assertIn("| 0 / 1 | 3 / 0 |", row)

        # A failure in the last report must leave stdout empty.
        saved["regions"]["sha256"] = "0" * 64
        with TemporaryDirectory() as tmp:
            invalid = Path(tmp) / "invalid.json"
            invalid.write_text(json.dumps(saved))
            failed = subprocess.run([*cmd, invalid], capture_output=True, check=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertEqual(failed.stdout, b"")
        self.assertIn(b"regions differs from the measured report", failed.stderr)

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
        # One changed article occurs in all three matched measurements.
        page = reports["replay"]["ids"][0]
        row = list(reports["replay"]["rows"]["article"][0])
        row[-1] = "a" * 64
        reports["articles"]["changes"]["default"][page] = row
        for name in ("replay", "go"):
            reports[name]["rows"]["article"][0] = row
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
            for name in ("replay", "go"):
                delta = saved[name].pop("article_changes")
                self.assertEqual(delta, {page: row})
                with self.assertRaisesRegex(ValueError, "article replay drift"):
                    paired.check_overlap(saved)
                saved[name]["article_changes"] = delta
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
