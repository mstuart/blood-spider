"""Verify the recorded card regression or replay another Spider build offline."""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from depth import run as depth

PIN = "961b9ba966f14a58957c8ca32417f168ac53b321c05319e01a0fb2c55cd327d0"


def expected():
    wcxb = depth.wcxb
    rows = depth.expected()
    raw = (HERE / "results.json").read_bytes()
    wcxb.require(wcxb.digest(raw) == PIN, "card evidence changed")
    report = json.loads(raw)
    wcxb.require(report["previous"] == depth.PIN, "wrong depth archive")
    for key, change in report["changes"].items():
        old = rows[key]
        wcxb.require(old[-2] == change[-2] == "ok" and old[-1] != change[-1], "invalid replacement")
        wcxb.require(old[0] + old[2] == change[0] + change[2] and old[3] + old[5] == change[3] + change[5],
                     "reference length changed")
        rows[key] = change
        print(key, "precision, recall, F1", wcxb.word_scores(change))
    scores = wcxb.summary(list(rows.values()), wcxb.archived()["snippet_totals"])
    wcxb.require(scores == report["scores"], "score drift")
    print("0.16 development", report["reader"], scores)
    print(len(report["changes"]), "changed pages of", len(rows))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--replay", type=Path)
    parser.add_argument("--wcxb", type=Path)
    args = parser.parse_args()
    if bool(args.replay) != bool(args.wcxb):
        parser.error("use --wcxb and --replay together")
    rows = expected()
    if args.replay:
        depth.replay(args.wcxb, args.replay.resolve(strict=True), rows)
