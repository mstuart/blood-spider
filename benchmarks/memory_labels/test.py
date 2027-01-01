"""Exercise the fixed corpus and scoring without binaries or third-party packages."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run


def archive(versions=run.CURRENT):
    return json.loads(run.ARCHIVES[versions].read_text())


class MemoryLabels(unittest.TestCase):
    def test_scoring(self):
        # Emit every direct hit, propose every relocation, suppress all in the last pair.
        results = {name: (["ok"] * 3 if "/direct/" in name else ["missing", "candidate", "recovered"])
                   + ["drift", "drift"] for name, *_ in run.cases()}
        self.assertEqual(len(results), 29)
        counts = run.summarize(results, run.LEGACY)
        self.assertEqual(counts, dict(correct=[10, 10, 20, 0, 0], wrong=[3, 3, 9, 0, 0],
                                      valid_review=[10, 10, 0, 20, 20], unsafe_withheld=[6, 6, 0, 9, 9]))
        del results["name/direct/alias"]
        with self.assertRaises(ValueError):
            run.summarize(results, run.LEGACY)

    def test_archives(self):
        old, new = archive(run.LEGACY), archive()
        run.verify(old, run.LEGACY, recorded=True)
        run.verify(new, run.CURRENT, recorded=True)
        self.assertEqual(old["results"], {k: v[:5] for k, v in new["results"].items()})
        self.assertEqual(new["counts"]["correct"], [10, 10, 20, 9, 18, 9, 18])
        self.assertEqual(new["counts"]["wrong"], [3, 3, 9, 0, 3, 0, 0])
        changes = {k for k, v in new["results"].items() if v[3:5] != v[5:]}
        self.assertEqual(changes, {f"{kind}/marker/retired-wrong" for kind in ("prefix", "name", "legend")})
        for report, versions in [(old, run.CURRENT), (new, run.LEGACY)]:
            with self.assertRaises(ValueError):
                run.verify(report, versions)

    def test_crossed_runs(self):
        for fault in ("order", "digests", "duplicate", "unrecorded", "dependency",
                      "fixtures", "columns", "counts", "status", "swapped", "stale"):
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                report = archive()
                hashes, labels = report["sha256"], report["columns"]
                row = report["results"]["prefix/marker/retired-wrong"]
                if fault == "order":
                    labels[3:5], labels[5:] = labels[5:], labels[3:5]
                elif fault == "digests":
                    hashes["0.59.0"], hashes["0.60.0"] = hashes["0.60.0"], hashes["0.59.0"]
                elif fault == "duplicate":
                    hashes["0.60.0"] = hashes["0.59.0"]
                elif fault == "unrecorded":
                    hashes["0.60.0"] = "c" * 64
                elif fault == "dependency":
                    report["lxml"] = "6.2.1"
                elif fault == "fixtures":
                    report["fixtures"] = "0" * 64
                elif fault == "columns":
                    row.pop()
                elif fault == "counts":
                    report["counts"]["correct"][6] += 1
                elif fault == "status":
                    row[5] = "candidate"  # Same totals, different review evidence.
                elif fault == "swapped":
                    row[3:5], row[5:] = row[5:], row[3:5]
                    report["counts"] = run.summarize(report["results"], run.CURRENT)
                else:
                    row[5:] = row[3:5]
                    report["counts"] = run.summarize(report["results"], run.CURRENT)
                run.verify(report, run.CURRENT, recorded=True)

    @patch.object(run, "invoke", side_effect=lambda b, flag: SimpleNamespace(stdout="spider " + b))
    def test_binary_order(self, invoke):
        a, b, c = run.CURRENT
        for versions in (run.LEGACY, run.CURRENT):
            self.assertEqual(run.check_binaries(versions), versions)
        for binaries in ((), (a,), (b, a), (a, c), (a, c, b), (a, b, b), (a, b, c, c)):
            with self.subTest(binaries=binaries), self.assertRaises(ValueError):
                run.check_binaries(binaries)


if __name__ == "__main__":
    unittest.main()
