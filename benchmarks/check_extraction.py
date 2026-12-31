"""Fail CI if a regression in a labeled extraction case silently returns a wrong value."""

import json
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
    # Both schemas should accept all 96 known answers,
    # without emitting a single wrong or ambiguous value.
    if len(totals) != 2:
        raise SystemExit("Expected catalog results with and without witnesses")
    for row in totals:
        correct, wrong, missed, rejected = map(int, row)
        if wrong or correct < 96 or correct + missed != 96 or rejected != 48:
            raise SystemExit(f"Catalog extraction changed. Review {row}")
    schedule = run("schedules.py", binary)
    counts = dict(pair.split("=") for pair in schedule[-1].split())
    if (counts["wrong"] != "0" or int(counts["correct"]) < 12
            or int(counts["correct"]) + int(counts["withheld"]) != 16):
        raise SystemExit(f"Schedule extraction changed. Review {counts}")
    # Keep actual decisions, including withheld fields, available for review.
    # Enforce minimum coverage independently of the recorded observations.
    departures = json.loads("\n".join(run("departures.py", binary)))
    saved = json.loads(Path(__file__).with_name("departures.json").read_text())
    if len(departures["runs"]) != 1:
        raise SystemExit("Expected a single Spider build")
    version, cases = next(iter(departures["runs"].items()))
    if version not in saved["runs"]:
        raise SystemExit(f"No reviewed departures for {version}. Run benchmarks/departures.py with the new binary")
    if cases != saved["runs"][version] or len(cases) != 4:
        raise SystemExit("Departure results changed. Review each returned platform")
    for case in cases:
        counts = case["counts"]
        minimum = {(False, None): 2, (True, None): 2, (False, 75): 11, (True, 75): 8}
        if (counts["wrong"] or counts["rejected"] != 6 or case["controls"] != 18
                or counts["correct"] < minimum[case["witness"], case["threshold"]]
                or counts["correct"] + counts["withheld"] != 12):
            raise SystemExit(f"Departure extraction changed. Review {counts}")
    print("Verified both catalog schemas, 16 talks and four runs of 18 departure pages")
