"""Exercise the follow-up verifier without access to any page text."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import development as dev


class Development(unittest.TestCase):
    def setUp(self):
        self.data, self.first = dev.reference()
        self.rows = {k: {n: r[n] for n in dev.MODES} for k, r in self.first.items()}
        self.one, self.two = list(self.rows)[:2]

    def test_bad_page_or_reader_order(self):
        for key, row in ((self.one, self.rows[self.one]), (self.two, self.rows[self.two])):
            with self.subTest(key=key):
                self.rows[key] = dict(reversed(row.items()))
                with self.assertRaisesRegex(ValueError, "reader modes"):
                    dev.check_rows(self.rows, self.first)
                self.rows[key] = row
        self.rows[self.one] = self.rows.pop(self.one)
        with self.assertRaisesRegex(ValueError, "page selection"):
            dev.check_rows(self.rows, self.first)
        self.rows.pop(self.one)
        with self.assertRaisesRegex(ValueError, "page selection"):
            dev.check_rows(self.rows, self.first)

    def test_reject_impossible_observation(self):
        self.rows[self.one][dev.MODES[0]] = [0, 1, 0, "empty", dev.digest("")]
        with self.assertRaises(ValueError):
            dev.analyze(self.rows, self.first, self.data["retained"])

    def test_detect_changed_summary_or_version(self):
        with patch.object(dev.study, "interval", return_value=[0, 0]):
            result = dev.build("spider 0.41.0", "f" * 64, self.rows, self.data, self.first)
            for key in ("version", "summary"):
                edited = {**result, key: "spider 0.42.0" if key == "version" else {}}
                with patch.object(Path, "read_bytes", return_value=dev.json.dumps(edited).encode()):
                    with self.assertRaisesRegex(ValueError, "report drift"):
                        dev.checked(Path("fixture"), self.data, self.first)


if __name__ == "__main__":
    unittest.main()
