"""Check later filters against the same 176 known pages, including every regression."""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import development as dev
from run import digest, f1, require

ARCHIVE = HERE / "refinement.json"
PIN = "61cefbe09cde22087920c43727dfc75cf3d4d97ff40bc57fc54c43bf67326fee"


def baseline():
    cohort, prior = dev.previous()
    raw = dev.ARCHIVE.read_bytes()
    require(digest(raw) == dev.PIN, "wrong 0.25 archive")
    saved = json.loads(raw)
    require(saved["scores"] == dev.analyze(saved, cohort, prior), "0.25 scores changed")
    return cohort, prior, saved


def summarize(data, cohort, prior, saved):
    require(data["previous"] == dev.PIN and set(data["changes"]) == set(dev.MODES), "invalid modes")
    merged = {"first": dev.FIRST, "changes": {}}
    counts = {}
    for mode, flags in dev.MODES.items():
        base = saved["changes"][mode]
        patch = data["changes"][mode]
        require(set(patch) <= set(cohort), "unknown page")
        revised = merged["changes"][mode] = dict(base)
        better = worse = 0
        for key, entry in patch.items():
            original = prior[key][flags[0]]
            old = base.get(key, original)
            require(entry != old, "unexpected duplicate")
            size = prior[key]["words"]
            delta = f1(entry, size, 1) - f1(old, size, 1)
            better += int(delta > 0)
            worse += int(delta < 0)
            if entry == original:
                revised.pop(key, None)
            else:
                revised[key] = entry
        counts[mode] = dict(better=better, worse=worse, changed=len(patch))
    scores = dev.analyze(merged, cohort, prior)
    for mode, changes in counts.items():
        scores[mode].update(changes)
    return scores


def measure(exe, corpus, cohort, prior, saved):
    result = dev.measure(exe, corpus, cohort, prior)
    result.pop("first")
    result["previous"] = dev.PIN
    for mode, flags in dev.MODES.items():
        old = saved["changes"][mode]
        current = result["changes"][mode]
        diff = {}
        for key in cohort:
            base = prior[key][flags[0]]
            row = current.get(key, base)
            if row != old.get(key, base):
                diff[key] = row
        result["changes"][mode] = diff
    result["scores"] = summarize(result, cohort, prior, saved)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--create", type=Path)
    action.add_argument("--diagnose", type=Path)
    action.add_argument("--replay", type=Path)
    action.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify == bool(args.corpus):
        parser.error("provide --corpus only with a live binary")
    cohort, prior, saved = baseline()
    if args.verify or args.replay:
        raw = ARCHIVE.read_bytes()
        require(digest(raw) == PIN, "wrong refinement archive")
        expected = json.loads(raw)
        require(expected["scores"] == summarize(expected, cohort, prior, saved), "scores changed")
        if args.verify:
            print(json.dumps(expected["scores"], indent=2))
            return
    binary = (args.create or args.diagnose or args.replay).resolve(strict=True)
    result = measure(binary, args.corpus, cohort, prior, saved)
    if args.replay:
        require(result["changes"] == expected["changes"], "different page results")
        print(f"Matched all five modes on {len(cohort)} development pages")
        return
    print(json.dumps(result["scores"], indent=2))
    if args.create:
        with ARCHIVE.open("x") as out:
            json.dump(result, out, indent=2, sort_keys=True)
            out.write("\n")


if __name__ == "__main__":
    main()
