"""Check branch identity, replay outcomes and the saved comparison without lxml or Spider."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from . import named
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import named


class NamedControls(unittest.TestCase):
    def test_frame(self):
        rows = [dict(key=b, ok=True, data=dict(branch=b, available=v),
                     status=dict(branch="ok", available="ok")) for b, v in (("Shore", 23), ("Central", 13))]
        frame = dict(ok=True, rows=rows)
        self.assertEqual(named.unpack(frame), {"Central": ["ok", 13], "Shore": ["ok", 23]})
        for invalid in (rows[:1], rows * 2, [rows[0], rows[0]], [dict(rows[0], key="Central"), rows[1]]):
            with self.assertRaises(ValueError):
                named.unpack(dict(ok=True, rows=invalid))
        with self.assertRaisesRegex(ValueError, "frame"):
            named.unpack(dict(ok=False, rows=rows))

    def test_archive(self):
        report = named.read(named.ARCHIVE)
        reference = named.read(named.run.ARCHIVE)
        self.assertEqual(report["build"], reference["builds"]["current"])
        summary = named.verify(report)
        for policy in named.POLICIES:
            recovered = 6 if policy == "baseline.recover_75" else 0
            self.assertEqual(summary[policy], dict(verified=14, wrong_ok=0, recovered=recovered,
                                                   wrong_recovered=0, withheld=6 - recovered, candidate=0))
        for peer in named.run.PEERS:
            self.assertEqual(summary[peer], reference["summary"][peer])

    def test_tampering(self):
        for path, value in (
            ("schema/key", "id"),
            ("expected/Shore", 13),
            ("reference_fixtures_sha256", "0" * 64),
            ("cases/rowlink.swap/memory21.strict/Central", ["ok", 23]),
            ("cases/colplain.swap/memory12.recover_75/Shore", ["drift", 23]),
            ("cases/collink.swap/baseline.recover_75/Central", ["ok", 13]),
            ("summary/lxml.position/wrong", 0),
            ("summary/baseline.strict/verified", 14.0),
        ):
            report = named.read(named.ARCHIVE)
            *keys, field = path.split("/")
            target = report
            for key in keys:
                target = target[key]
            target[field] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                named.verify(report)

    def test_cli(self):
        report = named.read(named.ARCHIVE)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            command = [sys.executable, "-IBS", named.__file__, "--verify", path]
            path.write_text(json.dumps(report))
            self.assertEqual(json.loads(subprocess.check_output(command)), report["summary"])
            del report["cases"]["rowplain.swap"]["memory21.recover_75"]
            path.write_text(json.dumps(report))
            proc = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("rowplain.swap wrong policies", proc.stderr)


if __name__ == "__main__":
    unittest.main()
