"""Standard-library checks for the warm table timing comparison."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import timing as t


class Timing(unittest.TestCase):
    def test_order(self):
        orders = [t.order(i) for i in range(t.ROUNDS)]
        for key in t.CASES:
            self.assertEqual(sum(batch[0][0] == key for batch in orders), 4)
            for name in t.READERS:
                positions = sorted(batch.index((key, name)) for batch in orders)
                self.assertEqual(positions, list(range(8)))

    def test_output_drift(self):
        reference = dict(status="ok", markdown_sha256=t.digest("one"))
        t.check("before", [SimpleNamespace(ok=True, error=None, value="one")], reference)
        with self.assertRaises(ValueError):
            t.check("after", [SimpleNamespace(ok=False, error=None, value="one")], reference)
        with self.assertRaises(ValueError):
            t.check("trafilatura", "two", reference)

    def test_historical_timing_is_bound_to_its_own_sources_and_rows(self):
        quality = json.loads((t.HERE / "table50.json").read_bytes())
        saved = json.loads((t.HERE / "timings50.json").read_bytes())
        t.verify(quality, saved)
        for field in ("client_sha256", "runner_sha256", "timing_sha256", "quality_sha256"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "report changed"):
                t.verify(quality, {**saved, field: "f" * 64})
        saved["rounds_ns"][0][0][2] += 1
        with self.assertRaisesRegex(ValueError, "report changed"):
            t.verify(quality, saved)

    def test_report(self):
        env = dict(python="3.12.0", platform="linux", cpus=[1])
        rows = {key: {name: dict(status="ok") for name in t.READERS} for key in t.CASES}
        quality = dict(report_sha256="a" * 64, rows=rows)
        rounds = [[[key, name, (i + 1) * 1000000] for key, name in t.order(i)]
                  for i in range(t.ROUNDS)]
        saved = t.report(quality, env, rounds)
        t.verify(quality, saved)
        self.assertEqual(saved["median_ms"][t.CASES[0]]["before"], 4.5)
        saved["median_ms"][t.CASES[0]]["before"] = 4
        with self.assertRaisesRegex(ValueError, "report changed"):
            t.verify(quality, saved)
        rounds[0][0][2] = True
        with self.assertRaisesRegex(ValueError, "invalid duration"):
            t.report(quality, env, rounds)
        rounds[0].reverse()
        with self.assertRaisesRegex(ValueError, "conversion order"):
            t.report(quality, env, rounds)


if __name__ == "__main__":
    unittest.main()
