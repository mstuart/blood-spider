"""Compare two development replays of the same DAnIEL sample."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import development as dev
from experiment import f1, require, unique


def expand(source, group, old):
    require(isinstance(source, dict), "expected a development report")
    expected = dev.report(source["version"], source["changes"], group, old)
    require(source == expected, "report or cohort changed")
    return {key: source["changes"].get(key, row["candidate"]) for key, row in old.items()}


def compare(before, after, group):
    require(before.keys() == after.keys() == group.keys(), "different cohorts")
    results = {}
    for key, meta in sorted(group.items()):
        a, b = before[key], after[key]
        if a == b:
            continue
        words = meta[4]
        results[key] = {
            "language": meta[0],
            "site": meta[1],
            "word": [f1(v, words, 1) for v in (a, b)],
            "four": [f1(v, words, 4) for v in (a, b)],
            "matched_delta": b[1] - a[1],
            "extra_delta": (b[0] - b[1]) - (a[0] - a[1]),
            "status": [a[3], b[3]],
        }
    summary = {
        "changed_pages": len(results),
        "changed_sites": len({v["site"] for v in results.values()}),
        "languages": dict(sorted(Counter(v["language"] for v in results.values()).items())),
        "matched_delta": sum(v["matched_delta"] for v in results.values()),
        "extra_delta": sum(v["extra_delta"] for v in results.values()),
        "lost_matches": sum(v["matched_delta"] < 0 for v in results.values()),
    }
    for metric in ("word", "four"):
        pairs = [r[metric] for r in results.values()]
        summary[metric] = {
            "higher": sum(a < b for a, b in pairs),
            "lower": sum(a > b for a, b in pairs),
            "tied": len(group) - sum(a != b for a, b in pairs),
        }
    return {"summary": summary, "changes": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    data, old = dev.baseline()
    group = data["retained"]
    before, after = [json.loads(path.read_bytes(), object_pairs_hook=unique)
                     for path in (args.before, args.after)]
    scores = compare(expand(before, group, old), expand(after, group, old), group)
    print(json.dumps({
        "before": before["version"],
        "after": after["version"],
        "scores": [before["current"], after["current"]],
        **scores,
    }, indent=2))


if __name__ == "__main__":
    main()
