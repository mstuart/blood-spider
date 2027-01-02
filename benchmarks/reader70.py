"""Check the 0.70 reader archives or the reviewed candidate changes.

Use one dataset per invocation. Each original verifier imports its own run.py.
The collections check includes all four saved-file option combinations.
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
CANDIDATE = "e4c8341be3500d7cf02f868c202dd5fea29f69f8f433632107e6511983164960"
CONTROLS = "9fec5ca6319a509acf09a893398fe695537417cbd4083f3d0387cd196a2b3b21"


def require(value, message):
    if not value:
        raise ValueError(message)


def check_gain(name, old, new, expected):
    require(old < new == expected, f"{name} candidate F1 changed")
    print(f"{name} F1 {old:.10f} -> {new:.10f}")


def dragnet(delta, binary, data, candidate=None):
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

    def apply(index, row):
        i = int(index)
        require(0 <= i < len(rows) and str(i) == index, "wrong development position")
        before = rows[i]
        require(row[4] == before[4] == "ok" and row[5] != before[5]
                and row[0] + row[2] == before[0] + before[2] and row[0] > before[0]
                and row[1] < before[1], "unexpected development change")
        rows[i] = row

    patch = delta["patch"]
    for index, row in patch.items():
        apply(index, row)
    expected_scores = dict(baseline["scores"], dev=body.run.scores(rows))
    require(delta["scores"] == expected_scores, "Dragnet scores changed")
    if candidate:
        index, row = str(candidate["dev_index"]), candidate["row"]
        require(index not in patch, "wrong candidate position")
        apply(index, row)
        patch = patch | {index: row}
        expected_scores["dev"] = body.run.scores(rows)
        check_gain("Dragnet dev", delta["scores"]["dev"]["f1"],
                   expected_scores["dev"]["f1"], candidate["dev_f1"])
    if binary:
        actual = body.incremental(body.layouts.measure(binary, data), layouts)
        body.layouts.compare(actual, dict(changes=dict(expected, dev=patch), scores=expected_scores))
        print("Matched 200 development and 292 previously held-out pages")


def wcxb(delta, binary, data, candidate=None):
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
    if candidate:
        changes[candidate["id"]] = candidate["row"]
        scores = dev.analyze(changes, original)["scores"]
        check_gain("WCXB word", delta["scores"]["word"]["f1"], scores["word"]["f1"], candidate["word_f1"])
    if binary:
        info, observed = dev.measure(binary, data, cohort, original)
        require(observed == changes, "WCXB counts, statuses or outputs changed")
        print("Matched all 295 previously scored articles", info)


def collections(binary, data, candidate):
    # The original protocol pins the bytes of collections/run.py. Reuse it unchanged.
    sys.path.insert(0, str(ROOT / "controls"))
    import run as controls

    manifest, defaults = controls.baseline()
    raw = (ROOT / "controls/results.json").read_bytes()
    require(controls.digest(raw) == CONTROLS, "changed controls archive")
    options = json.loads(raw)
    controls.verify(manifest, defaults, options)
    if candidate:
        group = defaults["evaluation"]
        extra = options["groups"]["evaluation"]
        pages = manifest["evaluation"]["rows"]
        key, row = candidate["evaluation_id"], candidate["row"]
        i = group["ids"].index(key)
        controls.protocol.check_row("article", pages[key], row)
        labels = [page[-2:] for page in pages.values()]
        for source, mode in ((group, "article"), (extra, "article_large")):
            rows = source["readers"][mode]
            before = controls.wcxb.summary(rows, labels)
            rows[i] = row
            after = controls.wcxb.summary(rows, labels)
            check_gain(f"evaluation {mode} word", before["word"]["f1"],
                       after["word"]["f1"], candidate[mode + "_word_f1"])
        # The paired option scores use the matching default article predictions.
        extra["scores"] = controls.summarize(pages, group["readers"], extra["readers"])
    if binary:
        controls.protocol.replay(data, binary, manifest, defaults)
        controls.run(binary, data, manifest, defaults, options)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dataset", choices=["dragnet", "wcxb", "collections"])
    cli.add_argument("--candidate", action="store_true", help="include the reviewed changes after 0.70")
    cli.add_argument("--spider", type=Path)
    cli.add_argument("--data", type=Path)
    args = cli.parse_args()
    if bool(args.spider) != bool(args.data):
        cli.error("provide both --spider and --data for a live replay")
    binary = args.spider.resolve(strict=True) if args.spider else None
    candidate = None
    if args.candidate:
        raw = (ROOT / "reader70-candidate.json").read_bytes()
        require(hashlib.sha256(raw).hexdigest() == CANDIDATE, "changed candidate archive")
        candidate = json.loads(raw)[args.dataset]
    if args.dataset == "collections":
        collections(binary, args.data, candidate)
    else:
        raw = (ROOT / "reader70.json").read_bytes()
        require(hashlib.sha256(raw).hexdigest() == PIN, "changed reader archive")
        delta = json.loads(raw)[args.dataset]
        require(len(delta["patch"]) == 1, "expected one reviewed change")
        check = dragnet if args.dataset == "dragnet" else wcxb
        check(delta, binary, args.data, candidate)
    print("Verified", args.dataset, "candidate" if args.candidate else "0.70", "reader archive")
