"""Verify the article layout regression or replay a Spider binary on the same 330 pages."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PIN = "58b83a321c5c59d917099719be73453ceb9259c8dc5288be18dfac4c096ed025"


def expected(rows):
    data = (reserved.HERE / "results.json").read_bytes()
    wcxb.require(wcxb.digest(data) == reserved.ARCHIVE_PIN, "prior evidence changed")
    report = json.loads(data)
    reserved.verify(report, rows, frozen=True)
    raw = (HERE / "results.json").read_bytes()
    wcxb.require(wcxb.digest(raw) == PIN, "regression evidence changed")
    record = json.loads(raw)
    wcxb.require(record["previous"] == reserved.ARCHIVE_PIN, "wrong comparison")
    reader = report["readers"]["candidate"]
    print("0.16.0", reader["scores"])
    for key, updated in record["changes"].items():
        index = report["ids"].index(key)
        old = reader["rows"][index]
        wcxb.require(old[-2] == "abstain" and updated[-2] == "ok", "wrong status change")
        wcxb.require(old[2] == updated[0] + updated[2] and old[5] == updated[3] + updated[5],
                     "changed reference length")
        reader["rows"][index] = updated
        print(key, "precision, recall, F1", wcxb.word_scores(updated))
    scores = wcxb.summary(reader["rows"], [item[-2:] for item in rows.values()])
    wcxb.require(scores == record["scores"], "aggregate drift")
    print("0.17 development", record["reader"], scores)
    print(len(record["changes"]), "changed pages of", len(rows))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--replay", type=Path)
    parser.add_argument("--wcxb", type=Path)
    parser.add_argument("--benchmarks", type=Path, default=HERE.parent)
    args = parser.parse_args()
    if bool(args.replay) != bool(args.wcxb):
        parser.error("use --wcxb and --replay together")
    sys.path.insert(0, str(args.benchmarks.resolve()))
    from reserved import run as reserved
    from wcxb import run as wcxb

    # Supply the same scorer the reserved CLI imports in its main block.
    reserved.wcxb = wcxb
    pages = reserved.manifest()
    comparison = expected(pages)
    if args.replay:
        reserved.replay(args.replay.resolve(strict=True), args.wcxb, pages, comparison)
