"""Regenerate or check the integer model from an authorized WebMainBench file.

Use Python 3.12 with numpy==2.3.5, scipy==1.17.0 and scikit-learn==1.8.0.
Set $py to Python 3.12 with the packages in benchmarks/articles/requirements.txt.
The combined command uses a temporary directory for numeric features only.

    r=benchmarks/regions
    python3 -IB "$r/focus_train.py" --full "$src" --audit-python "$py" --check src/focus_model.blood

To repeat a fit from the same matrix, use a private scratch directory outside the checkout.

    "$py" -IB "$r/focus_features.py" --full "$src" --output "$tmp/fit.jsonl"
    python3 -IB "$r/focus_train.py" --rows "$tmp/fit.jsonl" --output "$tmp/focus_model.blood"

--check compares bytes. --output creates a new file. Neither overwrites an existing model.
"""

import argparse
import json
import subprocess
import sys
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import focus_features as features
from focus_export import export
from webmain.run import require

PACKAGES = {"numpy": "2.3.5", "scipy": "1.17.0", "scikit-learn": "1.8.0"}


def environment():
    require(sys.version_info[:2] == (3, 12), "use Python 3.12")
    for package, pin in PACKAGES.items():
        require(version(package) == pin, f"install {package}=={pin}")


def matrix(path):
    import numpy as np

    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == features.MATRIX_SHA256, "training matrix changed")
    data = np.fromiter((json.loads(line) for line in BytesIO(raw)), dtype=(np.int32, 4 + features.FEATURES))
    require(data.shape == (features.ROW_COUNT, 4 + features.FEATURES), "incorrect training matrix shape")
    return data


def fit(data):
    from sklearn.ensemble import HistGradientBoostingClassifier
    from threadpoolctl import threadpool_limits

    # Group zero was set aside for an exploratory fit. The published fit uses
    # all five groups in source order. None of the four metadata columns is a predictor.
    _, labels, run_tokens, gold_tokens = data[:, :4].T
    weights = (run_tokens ** 0.65) / (gold_tokens ** 0.6)
    model = HistGradientBoostingClassifier(
        max_iter=60,
        max_leaf_nodes=15,
        max_depth=6,
        min_samples_leaf=80,
        l2_regularization=0.15,
        learning_rate=0.135,
        random_state=88,
        early_stopping=False,
    )
    with threadpool_limits(limits=1):
        return model.fit(data[:, 4:].copy(), labels.copy(), sample_weight=weights)


def prepare(full, python):
    with TemporaryDirectory(prefix="spider-focus-") as scratch:
        path = Path(scratch) / "fit.jsonl"
        subprocess.run(
            [python, "-IB", HERE / "focus_features.py", "--full", full, "--output", path],
            check=True,
        )
        return matrix(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--full", type=Path, help="pinned WebMainBench JSONL or gzip file")
    inputs.add_argument("--rows", type=Path, help="numeric JSONL produced by focus_features.py")
    parser.add_argument("--audit-python", help="Python with the region audit dependencies for --full")
    outputs = parser.add_mutually_exclusive_group(required=True)
    outputs.add_argument("--check", type=Path, help="compare with an existing Blood file")
    outputs.add_argument("--output", type=Path, help="create a new Blood file")
    args = parser.parse_args(argv)
    if args.rows and args.audit_python:
        parser.error("--audit-python requires --full")
    environment()
    data = matrix(args.rows) if args.rows else prepare(args.full, args.audit_python or sys.executable)
    source = export(fit(data)).encode()
    if args.check:
        require(args.check.read_bytes() == source, "generated Blood source differs")
    else:
        with args.output.open("xb") as out:
            out.write(source)
    print(json.dumps({"rows": len(data), "features": features.FEATURES, "sha256": sha256(source).hexdigest()}))


if __name__ == "__main__":
    main()
