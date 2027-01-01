"""Compare two verified compact reader records, including changed text with tied scores."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paired
from regions import development
from webmain.run import f1, require


def compare(cohort, before, after):
    require(cohort.keys() == before.keys() == after.keys(), "different pages")
    changes = []
    for key in sorted(cohort):
        left, right = before[key], after[key]
        if left == right:
            continue
        size = cohort[key][5]
        for row in (left, right):
            development.check_row(row, size)
        changes.append(dict(
            id=key, status=[left[3], right[3]],
            matches=right[1] - left[1], extras=(right[0] - right[1]) - (left[0] - left[1]),
            sequences=right[2] - left[2],
            word=f1(right, size, 1) - f1(left, size, 1),
            four=f1(right, size, 4) - f1(left, size, 4),
        ))
    result = dict(pages=len(cohort), changed=len(changes))
    for k in ("matches", "extras", "sequences"):
        result[k] = sum(r[k] for r in changes)
    for metric in ("word", "four"):
        result[metric] = dict(
            better=sum(r[metric] > 0 for r in changes),
            worse=sum(r[metric] < 0 for r in changes),
            tied=len(cohort) - sum(r[metric] != 0 for r in changes),
        )
    return dict(summary=result, changes=changes)


def records(path):
    data = paired.load(path)
    require(data["spider"] != paired.PIN, "use a compact report with a build and CPU")
    return {name: paired.reconstruct(name, data[name], data["spider"], data["cpu"])
            for name in ("mixed", "regions")}


def run(left, right):
    builds = (records(left), records(right))
    results = {}
    for name, (source, baseline) in paired.mixed.archive().items():
        rows = [baseline["spider"] | b["mixed"]["groups"][name]["changes"]["after"]
                for b in builds]
        results[name] = compare(source["retained"], *rows)
    source, baseline = development.baseline()
    first = {key: row["candidate"] for key, row in baseline.items()}
    results["webmainbench"] = compare(source["retained"],
                                      *(first | b["regions"]["changes"] for b in builds))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--pages", action="store_true", help="include changed page IDs and deltas")
    args = parser.parse_args()
    result = run(args.before, args.after)
    if not args.pages:
        result = {k: item["summary"] for k, item in result.items()}
    print(json.dumps(result, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
