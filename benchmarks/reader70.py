"""Check the two 0.70 deltas on top of the existing reader archives.

Use one dataset per invocation. Each original verifier imports its own run.py.
A live release check compares every status, count and digest at its original
position. A change to any other page requires another review.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PIN = "76402e707b8941ea281a47773068eaa7d13cfc215c4c0d61339238e3da800441"


def require(value, message):
    if not value:
        raise ValueError(message)


def dragnet(delta, binary, data):
    sys.path.insert(0, str(ROOT / "unseen"))
    import body

    layouts = body.layouts.archived()
    baseline = body.archived(layouts)
    require(delta["previous"] == body.REPORT_PIN, "wrong Dragnet baseline")
    expected = baseline["changes"]
    require(not expected["dev"] and len(expected["holdout"]) == 23, "body archive drift")
    rows = body.layouts.reference("dev")["rows"]
    for index, row in layouts["changes"]["dev"].items():
        rows[int(index)] = row
    for index, row in delta["patch"].items():
        i = int(index)
        require(0 <= i < len(rows) and str(i) == index, "wrong development position")
        before = rows[i]
        require(row[4] == before[4] == "ok" and row[5] != before[5]
                and row[0] + row[2] == before[0] + before[2] and row[0] > before[0]
                and row[1] < before[1], "unexpected development change")
        rows[i] = row
    expected_scores = dict(baseline["scores"], dev=body.run.scores(rows))
    require(delta["scores"] == expected_scores, "Dragnet scores changed")
    if binary:
        actual = body.incremental(body.layouts.measure(binary, data), layouts)
        body.layouts.compare(actual, dict(changes=dict(expected, dev=delta["patch"]), scores=expected_scores))
        print("Matched 200 development and 292 previously held-out pages")


def wcxb(delta, binary, data):
    sys.path.insert(0, str(ROOT / "prospective"))
    import development as dev

    cohort, original = dev.previous()
    raw = dev.DELTA.read_bytes()
    require(dev.digest(raw) == dev.PIN == delta["previous"], "wrong WCXB baseline")
    previous = json.loads(raw)
    dev.verify(previous, original)
    changes = previous["changes"] | delta["patch"]
    measured = dev.analyze(changes, original)
    require(delta["scores"] == measured["scores"] and changes != previous["changes"],
            "WCXB scores changed")
    if binary:
        info, observed = dev.measure(binary, data, cohort, original)
        require(observed == changes, "WCXB counts, statuses or outputs changed")
        print("Matched all 295 previously scored articles", info)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dataset", choices=["dragnet", "wcxb"])
    cli.add_argument("--spider", type=Path)
    cli.add_argument("--data", type=Path)
    args = cli.parse_args()
    if bool(args.spider) != bool(args.data):
        cli.error("provide both --spider and --data for a live replay")
    raw = (ROOT / "reader70.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PIN, "changed reader archive")
    delta = json.loads(raw)[args.dataset]
    require(len(delta["patch"]) == 1, "expected one reviewed change")
    check = dragnet if args.dataset == "dragnet" else wcxb
    check(delta, args.spider.resolve(strict=True) if args.spider else None, args.data)
    print("Verified", args.dataset, "0.70 reader archive")
