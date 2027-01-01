"""Run with the fitting Python. No corpus or production model required."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

sys.path.insert(0, str(Path(__file__).resolve().parent))
import focus_train as train


def sample():
    # Every site group contributes both classes and a distinct range of run lengths.
    return np.array(
        [[i % 5, i % 2, i + 1, 400, i % 2, *([0] * 87)] for i in range(400)],
        dtype=np.int32,
    )


class Regeneration(unittest.TestCase):
    def test_all_groups_and_weights(self):
        data = sample()
        with patch.object(HistGradientBoostingClassifier, "fit", autospec=True) as fit:
            train.fit(data)
        model, predictors, labels = fit.call_args.args
        np.testing.assert_array_equal(predictors, data[:, 4:])
        np.testing.assert_array_equal(labels, data[:, 1])
        np.testing.assert_array_equal(
            fit.call_args.kwargs["sample_weight"], data[:, 2] ** 0.65 / data[:, 3] ** 0.6
        )
        self.assertEqual((model.max_iter, model.max_leaf_nodes, model.max_depth, model.min_samples_leaf),
                         (60, 15, 6, 80))
        self.assertEqual((model.l2_regularization, model.learning_rate, model.random_state, model.early_stopping),
                         (0.15, 0.135, 88, False))

    def test_numeric_matrix_must_match(self):
        data = sample()
        raw = b"".join((json.dumps(row) + "\n").encode() for row in data.tolist())
        with (
            TemporaryDirectory() as directory,
            patch.object(train.features, "MATRIX_SHA256", sha256(raw).hexdigest()),
            patch.object(train.features, "ROW_COUNT", len(data)),
        ):
            path = Path(directory) / "rows"
            path.write_bytes(raw)
            loaded = train.matrix(path)
            self.assertEqual(loaded.dtype, np.int32)
            np.testing.assert_array_equal(loaded, data)
            with patch.object(train.features, "ROW_COUNT", 1), self.assertRaisesRegex(ValueError, "shape"):
                train.matrix(path)
            path.write_bytes(raw + b"\n")
            with self.assertRaisesRegex(ValueError, "matrix changed"):
                train.matrix(path)

    def test_combined_command_uses_private_temporary_rows(self):
        def produce(args, check):
            self.assertTrue(check)
            self.assertEqual(args[:-1], [
                "audit-python", "-IB", train.HERE / "focus_features.py", "--full", Path("input"), "--output",
            ])
            args[-1].write_bytes(b"test")

        with patch.object(train.subprocess, "run", side_effect=produce), patch.object(train, "matrix") as load:
            train.prepare(Path("input"), "audit-python")
            temporary_file, = load.call_args.args
            self.assertFalse(temporary_file.exists())

    def test_fit_export_and_check_bytes(self):
        with (
            TemporaryDirectory() as directory,
            patch.object(train, "matrix", return_value=sample()),
            redirect_stdout(io.StringIO()) as out,
        ):
            path = Path(directory) / "model.blood"
            train.main(["--rows", "rows", "--output", str(path)])
            source = path.read_bytes()
            self.assertEqual(json.loads(out.getvalue()), {
                "rows": 400, "features": 88, "sha256": sha256(source).hexdigest(),
            })
            self.assertEqual(source.count(b"priv fn focus_tree_"), 60)
            self.assertIn(b"if x[0] <= 0", source)
            train.main(["--rows", "rows", "--check", str(path)])
            path.write_bytes(source.rstrip())
            with self.assertRaisesRegex(ValueError, "differs"):
                train.main(["--rows", "rows", "--check", str(path)])
            with self.assertRaises(FileExistsError):
                train.main(["--rows", "rows", "--output", str(path)])
            self.assertEqual(path.read_bytes(), source.rstrip())


if __name__ == "__main__":
    unittest.main()
