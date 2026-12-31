"""Verify Spider 0.22 body recovery offline or replay all 492 Dragnet pages."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import layouts
from layouts import SPLITS, run

REPORT = Path(__file__).with_name("body.json")
REPORT_PIN = "0306713e74e9e31ca3ec49164e507bdcdafadbb698982ff1acc97a256ddf8ca3"
FROZEN = "83e0cc8a93bae0657842d998897f084596fa3bb35b659c897abbe3e891d03632"
VERSION = "spider 0.22.0"


def incremental(measured, prior):
    # measure() records differences from 0.13. Leave the ten pinned 0.14
    # recoveries in layouts.json, but require the same rows (including SHA).
    changes = {}
    for split in SPLITS:
        earlier = prior["changes"][split]
        current = measured["changes"][split]
        drift = [int(i) for i, row in earlier.items() if current.get(i) != row]
        run.check(not drift, f"{split} earlier layout recoveries changed at {drift}")
        changes[split] = {i: row for i, row in current.items() if i not in earlier}
    return {**measured, "layouts_sha256": layouts.REPORT_PIN, "changes": changes}


def verify(report, prior):
    run.check(report["layouts_sha256"] == layouts.REPORT_PIN, "wrong layout baseline")
    run.check(set(report["changes"]) == set(report["scores"]) == set(SPLITS), "wrong splits")
    for split in SPLITS:
        pages = list(run.selection(split).values())
        rows = layouts.reference(split)["rows"]
        run.check(len(rows) == len(pages), f"wrong {split} denominator")
        for i, row in prior["changes"][split].items():
            rows[int(i)] = row

        expected = {str(i) for i, row in enumerate(rows) if row[4] == "abstain"}
        changed = report["changes"][split]
        run.check(len(expected) == (0 if split == "dev" else 23), "baseline abstentions changed")
        run.check(set(changed) == expected, f"{split} unexpected changes at {sorted(set(changed) ^ expected)}")
        for i, row in changed.items():
            matched, extra, missing, exact, status, digest = row
            run.check(all(type(n) is int and n >= 0 for n in row[:4]), "invalid gram count")
            run.check(matched > 0 and matched + missing == max(1, pages[int(i)][-1] - 3),
                      "no match or wrong reference length")
            run.check(exact in (0, 1) and (not exact or extra == missing == 0), "invalid exact match")
            run.check(status == "ok" and re.fullmatch("[0-9a-f]{64}", digest) and digest != run.digest(""),
                      "invalid recovered output")
            rows[int(i)] = row
        run.check(report["scores"][split] == run.scores(rows), f"{split} score drift")


def archived(prior):
    raw = REPORT.read_bytes()
    run.check(sha256(raw).hexdigest() == REPORT_PIN, "body archive changed")
    report = json.loads(raw)
    run.check(report["executable"] == {"version": VERSION, "sha256": FROZEN}, "wrong build metadata")
    verify(report, prior)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="check the pinned archive offline (default)")
    mode.add_argument("--create", action="store_true", help="measure a new 0.22.0 archive")
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--dragnet", type=Path)
    parser.add_argument("--output", type=Path, help="new file for a successful replay or archive")
    args = parser.parse_args()
    if args.verify and (args.spider or args.dragnet or args.output):
        parser.error("--verify is offline")
    if bool(args.spider) != bool(args.dragnet) or (args.output and not args.spider):
        parser.error("supply both --spider and --dragnet to replay")
    if args.create and not args.output:
        parser.error("--create requires --spider, --dragnet and --output")
    if args.output and args.output.exists():
        parser.error("choose a new output file")

    prior = layouts.archived()
    if not args.create:
        report = archived(prior)
    if args.spider:
        binary = args.spider.resolve(strict=True)
        measured = layouts.measure(binary, args.dragnet)
        replay = incremental(measured, prior)
        verify(replay, prior)
        if args.create:
            run.check(replay["executable"]["version"] == VERSION, f"expected {VERSION}")
        else:
            # Both deltas now refer to the same verified 0.14 baseline.
            layouts.compare(replay, report)
        report = replay
        if args.output:
            raw = (json.dumps(report, indent=2) + "\n").encode()
            with args.output.open("xb") as out:
                out.write(raw)
            print("Report SHA-256", sha256(raw).hexdigest())
    print("Verified 23 recoveries on 492 previously scored pages", report["executable"], report["scores"])


if __name__ == "__main__":
    main()
