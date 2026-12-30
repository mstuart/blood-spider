"""Fail CI if a catalog or schedule regression silently returns a wrong value."""

from pathlib import Path
import subprocess
import sys


def run(script, binary):
    return subprocess.check_output(
        [sys.executable, Path(__file__).with_name(script), binary],
        text=True, timeout=90,
    ).splitlines()


if __name__ == "__main__":
    binary = sys.argv[1]
    totals = [line.split()[1:] for line in run("catalog_drift.py", binary)
              if line.startswith("total ")]
    # Both schemas should accept at least 87 of the 96 known answers,
    # without emitting a single wrong or ambiguous value.
    if len(totals) != 2:
        raise SystemExit("Expected catalog results with and without witnesses")
    for row in totals:
        correct, wrong, missed, rejected = map(int, row)
        if wrong or correct < 87 or correct + missed != 96 or rejected != 48:
            raise SystemExit(f"Catalog extraction changed. Review {row}")
    schedule = run("schedules.py", binary)
    counts = dict(pair.split("=") for pair in schedule[-1].split())
    if (counts["wrong"] != "0" or int(counts["correct"]) < 4
            or int(counts["correct"]) + int(counts["withheld"]) != 16):
        raise SystemExit(f"Schedule extraction changed. Review {counts}")
    print("Verified both catalog schemas and the event schedule cases")
