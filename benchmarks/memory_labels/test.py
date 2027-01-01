"""Exercise the fixed corpus and scoring without binaries or third-party packages."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import COLUMNS, VERSIONS, cases, fixture_digest, summarize, verify


class MemoryLabels(unittest.TestCase):
    def test_scoring(self):
        # Emit every direct hit, propose every relocation, suppress all in the last pair.
        results = {name: (["ok"] * 3 if "/direct/" in name else ["missing", "candidate", "recovered"])
                   + ["drift", "drift"] for name, *_ in cases()}
        self.assertEqual(len(results), 29)
        counts = summarize(results)
        self.assertEqual(counts, dict(correct=[10, 10, 20, 0, 0], wrong=[3, 3, 9, 0, 0],
                                      valid_review=[10, 10, 0, 20, 20], unsafe_withheld=[6, 6, 0, 9, 9]))
        report = dict(columns=COLUMNS, sha256=dict(zip(VERSIONS, ["a"*64, "b"*64])),
                      fixtures=fixture_digest(), lxml="6.1.1", results=results, counts=counts)
        verify(report)
        results["prefix/marker/wrong"][-1] = "recovered"
        with self.assertRaises(ValueError):
            verify(report)
        del results["name/direct/alias"]
        with self.assertRaises(ValueError):
            summarize(results)


if __name__ == "__main__":
    unittest.main()
