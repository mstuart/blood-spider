"""Verify the 0.15 reader regression record or replay a binary on all 150 WCXB pages."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "wcxb"))
import run as wcxb

PIN = "8a466c36fba31e211849f3e9aa427e4deabb45f264648ed441e9e3406e8893f1"


def expected():
    wcxb.check_scoring()
    original = wcxb.archived()
    raw = (HERE / "results.json").read_bytes()
    wcxb.require(wcxb.digest(raw) == PIN, "regression evidence changed")
    record = json.loads(raw)
    wcxb.require(record["archive"] == wcxb.ARCHIVE_PIN, "wrong WCXB archive")
    before = original["readers"]["candidate"]
    rows = dict(zip(original["ids"], before["rows"], strict=True))
    for key, changed in record["changes"].items():
        prior = rows[key]
        wcxb.require(prior[-2] == "exit 2" and changed[-2] == "ok", "unexpected status change")
        wcxb.require(prior[2] == changed[0] + changed[2] and prior[5] == changed[3] + changed[5],
                     "reference length changed")
        rows[key] = changed
        print(key, "precision, recall, F1", wcxb.word_scores(changed))
    scores = wcxb.summary(list(rows.values()), original["snippet_totals"])
    wcxb.require(scores == record["scores"], "score mismatch")
    print("0.14", before["scores"])
    print("0.15 development", record["reader"], scores)
    print(len(record["changes"]), "changed pages of", len(rows))
    return rows


def replay(repo, binary, rows):
    info = wcxb.articles.binary_info(binary)
    mismatches = []
    with TemporaryDirectory() as work:
        page = Path(work) / "page.html"
        for key, _, reference, raw in wcxb.inputs(repo):
            page.write_bytes(raw)
            row = wcxb.count(reference, *wcxb.articles.extract(binary, page))
            if row != rows[key]:
                mismatches.append(key)
    wcxb.require(wcxb.articles.binary_info(binary) == info, "executable changed")
    wcxb.require(not mismatches, f"unexpected output, status or counts on {mismatches}")
    print(info, len(rows), "pages matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--replay", type=Path)
    parser.add_argument("--wcxb", type=Path)
    args = parser.parse_args()
    if bool(args.replay) != bool(args.wcxb):
        parser.error("use --replay and --wcxb together")
    rows = expected()
    if args.replay:
        replay(args.wcxb, args.replay.resolve(), rows)
