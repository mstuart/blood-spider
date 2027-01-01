"""Standard-library tests for the stock grid and replay report."""

import json
import unittest
import xml.etree.ElementTree as ET

if __package__:
    from . import run
else:
    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import run


class HeaderControls(unittest.TestCase):
    def test_slot_and_branch_identity(self):
        for layout in run.LAYOUTS:
            for change in run.CHANGES:
                with self.subTest(layout=layout, change=change):
                    doc = ET.fromstring(run.page(layout, 3, change == "swap"))
                    headings = ["".join(th.itertext()) for th in doc.findall("thead/tr/th")]
                    rows = doc.findall("tbody/tr")
                    self.assertEqual([row.get("data-slot") for row in rows], ["1", "2"])
                    stock = {"".join(row[0].itertext()): int(row[headings.index("Available")].text)
                             for row in rows}
                    self.assertEqual(stock, {"Central": 13, "Shore": 23})
                    positional = [int(row[1].text) for row in rows]
                    self.assertEqual(positional, run.expected(layout, change)["lxml.position"])

    def test_publications(self):
        for status, value, metric in [("ok", 13, "verified"), ("ok", 73, "wrong_ok"),
                                      ("recovered", 13, "recovered"), ("recovered", 23, "wrong_recovered"),
                                      ("candidate", None, "candidate"), ("drift", None, "withheld")]:
            self.assertEqual(run.score(status, value, 13), metric)
        for status, value in [("ok", None), ("ok", True), ("candidate", 13), ("drift", 73), ("other", 13)]:
            with self.assertRaises(ValueError):
                run.score(status, value, 13)

    def test_replay_frame(self):
        rows = [dict(key=k, ok=True, data=dict(id=k, available=n), status=dict(id="ok", available="ok"))
                for k, n in (("1", 13), ("2", 23))]
        frame = dict(ok=True, rows=rows)
        self.assertEqual(run.unpack(frame), ["ok", 13, 23])
        with self.assertRaisesRegex(ValueError, "frame"):
            run.unpack(dict(ok=False, rows=rows))
        with self.assertRaisesRegex(ValueError, "key"):
            run.unpack(dict(ok=True, rows=[rows[0], rows[0]]))
        rows[1]["status"]["available"] = "recovered"
        with self.assertRaisesRegex(ValueError, "different"):
            run.unpack(frame)

    def test_verifier(self):
        cases = {f"{k}.{c}": run.expected(k, c) for k in run.LAYOUTS for c in run.CHANGES}
        builds = dict(previous=dict(version="spider 0.49.0", sha256="a" * 64),
                      current=dict(version="spider 0.51.0", sha256="b" * 64))
        report = dict(cases=cases, builds=builds, lxml="6.1.1", fixtures_sha256=run.fixture_digest(),
                      expected=[13, 23], summary=run.summarize(cases))
        summary = run.verify(json.loads(json.dumps(report)))
        self.assertEqual(summary["previous"]["wrong_ok"], 36)
        for reader in ("current", "migration"):
            self.assertEqual(summary[reader], dict(verified=60, wrong_ok=0, recovered=6,
                                                   wrong_recovered=0, withheld=54, candidate=0))
        self.assertEqual(summary["lxml.heading"]["correct"], 20)
        self.assertEqual(summary["lxml.position"]["wrong"], 10)
        with self.assertRaisesRegex(ValueError, "summary"):
            run.verify(dict(report, summary={}))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            json.loads('{"key": 1, "key": 2}', object_pairs_hook=run.unique)
        cases["rowlink.swap"]["migration.memory21.recover_75"] = ["ok", 23, 13]
        report["summary"] = run.summarize(cases)
        with self.assertRaisesRegex(ValueError, "rowlink.swap migration.memory21"):
            run.verify(report)
        del cases["colbutton.clean"]
        with self.assertRaisesRegex(ValueError, "cases"):
            run.verify(report)


if __name__ == "__main__":
    unittest.main()
