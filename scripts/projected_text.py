"""Check stale wrapper and witness text against a previously recorded page.

Use --before to reproduce the known false positives on Spider 0.19.0.
"""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

FARE = '<b class="fare" data-field="fare">42</b>'
PROOF = '<i class="proof">42</i>'
CASES = [
    ("deleted", "<del>42</del>", None),
    ("hidden", "<span hidden>42</span>", None),
    ("display-none", '<span style="display:none">42</span>', None),
    ("visible", "<span>54</span>", 54),
    ("empty", "<span hidden> </span>54", 54),
    ("space", "<span hidden>&nbsp;</span>54", 54),
]
WITNESSES = [
    ("deleted-witness", PROOF.replace("42", "<del>42</del>"), None),
    ("hidden-witness", f"<div hidden>{PROOF}</div>", None),
    ("active-witness", PROOF, 42),
]


def check(exe, folder, witness, legacy):
    field = {"name": "fare", "css": ".fare", "type": "integer"}
    if witness:
        field["witness"] = ".proof"
    schema = folder / "schema.json"
    schema.write_text(json.dumps({"fields": [field]}))
    page = folder / "page.html"
    page.write_text(f"<p>Fare {FARE}{PROOF if witness else ''}</p>")
    saved = folder / ("proof.json" if witness else "fare.json")
    subprocess.run([exe, "record", page, "--schema", schema, "--output", saved],
                   check=True, timeout=30)
    for name, body, current in WITNESSES if witness else CASES:
        markup = FARE + body if witness else FARE.replace("42", body)
        page.write_text(f"<p>Fare {markup}<em>54</em></p>")
        for threshold in (None, 75, 90):
            cmd = [exe, "extract", page, "--baseline", saved]
            if threshold:
                cmd.extend(["--recover-at", str(threshold)])
            result = subprocess.run(cmd, capture_output=True, timeout=30)
            expected = 42 if legacy and current is None else current
            assert result.returncode == int(expected is None), (name, threshold, result.stderr)
            row, = json.loads(result.stdout)
            finding, = row["checks"]
            assert row["data"]["fare"] == expected and row["ok"] == (expected is not None), row
            assert finding["status"] == ("drift" if expected is None else "ok"), finding
            if legacy and current is None:
                assert finding["confidence"] == 100, finding
            print(name, threshold or "strict", finding["status"], row["data"]["fare"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--before", action="store_true")
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    print(subprocess.check_output([binary, "--version"], text=True, timeout=10).strip())
    with TemporaryDirectory() as directory:
        for witness in (False, True):
            check(binary, Path(directory), witness, args.before)


if __name__ == "__main__":
    main()
