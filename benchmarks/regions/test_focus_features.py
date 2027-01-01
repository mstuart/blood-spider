"""Run with the region audit Python. All markup and labels are synthetic."""

import json
import sys
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import focus_features as features
import training

PAGE = """<html><head><title>Invisible</title></head><body><header><nav><a href="/">Café</a></nav></header>
<main id="Topic"><h1>Title</h1><article><p>Light <strong>from</strong> the pier.</p>
<p hidden>Hidden</p><aside aria-hidden="true">Hidden</aside><svg>Hidden</svg> Tail.</article></main>
<footer><button>Donate</button></footer></body></html>"""
GOLD = "title light from the pier".split()


def digest(rows):
    return sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


class Features(unittest.TestCase):
    def test_order_visibility_and_ancestry(self):
        runs = list(features.rows(PAGE))
        self.assertEqual([t for t, _ in runs], ["Café", "Title", "Light", "from", "the pier.", "Tail.", "Donate"])
        self.assertEqual(runs[0][1][19], 5)  # UTF-8 byte length
        self.assertEqual(list(features.labels(runs, GOLD)), [0, 1, 1, 1, 1, 0, 0])
        # Lock every feature against the original exploratory implementation.
        self.assertEqual(digest(runs), "fdf38d3ec00290fb70d186237e31e5d7b09df2537aa4eecb4f4a4920c09988f1")

    def test_larger_windows_and_no_heading(self):
        raw = '<article><div class="related"><p>shrine</p>' + "".join(
            f'<a>{i}</a>' if i % 3 == 0 else f'<p>{"x" * i}</p>' for i in range(100)
        ) + '</div></article>'
        runs = list(features.rows(raw))
        self.assertEqual(len(runs), 101)
        self.assertEqual(digest(runs), "b6a22d3f452d2449a083142a80d7e285d803f8126feb3d7b9a74a0084cd5f550")

    def test_label_context_and_skipped_punctuation(self):
        runs = [(text, []) for text in ("a", "!", "b", "noise", "c", "noise", "d e f x y z")]
        self.assertEqual(list(features.labels(runs, list("abcdef"))), [1, None, 1, 0, 0, 0, 1])
        for raw in ("<script>hidden()</script>", "<p>!</p>"):
            self.assertEqual(list(features.examples([("key", "000002", raw, GOLD)])), [])

    def test_numeric_rows_only_and_exclusive_creation(self):
        records = [("opaque", "000004abcdef", PAGE, GOLD)]
        rows = list(features.examples(records))
        self.assertEqual(rows[4][:4], [4, 1, 2, 5])
        self.assertTrue(all(len(row) == 92 and all(type(value) is int for value in row) for row in rows))
        expected = b"".join((json.dumps(row, separators=(",", ":")) + "\n").encode() for row in rows)
        with (
            TemporaryDirectory() as directory,
            patch.object(training, "records", return_value=records),
            patch.object(features, "ROW_COUNT", len(rows)),
            patch.object(features, "MATRIX_SHA256", sha256(expected).hexdigest()),
        ):
            path = Path(directory) / "rows"
            features.build("fixture", path)
            self.assertEqual(path.read_bytes(), expected)
            with self.assertRaises(FileExistsError):
                features.build("fixture", path)
            with patch.object(features, "ROW_COUNT", 1), self.assertRaisesRegex(ValueError, "matrix changed"):
                features.build("fixture", path.with_suffix(".short"))


if __name__ == "__main__":
    unittest.main()
