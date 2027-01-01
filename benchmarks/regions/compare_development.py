"""Compare two saved region development reports offline. Deltas are AFTER minus BEFORE."""

import argparse
import json
import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parent))
import development as dev


def load(path, prior, cohort):
    saved = json.loads(path.read_bytes(), object_pairs_hook=dev.ex.unique)
    changes = saved["changes"]
    expected = dev.report(saved["version"], saved["binary_sha256"], changes, prior, cohort,
                          focus=saved.get("mode") == "--focus")
    dev.require(saved == expected, f"report drift in {path}")
    # Each patch is relative to the first run, including when a later build reverts a page.
    rows = {k: changes.get(k, page["candidate"]) for k, page in prior.items()}
    return {field: saved[field] for field in ("version", "binary_sha256", "rows_sha256", "mode") if field in saved}, rows


def summarize(deltas, cohort):
    result = {"pages": len(deltas), "sites": len({cohort[k][0] for k in deltas})}
    for metric in dev.METRICS:
        values = {k: row[metric] for k, row in deltas.items()}
        result[metric] = {
            "site_difference": mean(dev.ex.sites(values, cohort)),
            "page_difference": mean(values.values()),
            "better": sum(d > 0 for d in values.values()),
            "worse": sum(d < 0 for d in values.values()),
            "tied": sum(d == 0 for d in values.values()),
        }
    return result


def compare(before, after, cohort):
    deltas, failures, regressions = {}, {}, {}
    for key, page in sorted(cohort.items()):
        old, new = before[key], after[key]
        if old[4] == new[4]:
            dev.require(old[:3] == new[:3], f"different counts on identical output for {key}")
        if old[3] == "ok" and new[3] != "ok":
            failures[key] = new[3]
        delta = {
            metric: dev.f1(new, page[5], n) - dev.f1(old, page[5], n)
            for metric, n in dev.METRICS.items()
        }
        delta.update(word_hits=new[1] - old[1], four_hits=new[2] - old[2])
        deltas[key] = delta
        if any(value < 0 for value in delta.values()):
            regressions[key] = {"style": page[7], **delta}

    return {
        **summarize(deltas, cohort),
        "changed_pages": sum(before[k] != after[k] for k in cohort),
        "changed_outputs": sum(before[k][4] != after[k][4] for k in cohort),
        "word_hits": dev.totals([row["word_hits"] for row in deltas.values()]),
        "four_hits": dev.totals([row["four_hits"] for row in deltas.values()]),
        "by_style": {
            style: summarize({k: d for k, d in deltas.items() if cohort[k][7] == style}, cohort)
            for style in sorted({page[7] for page in cohort.values()})
        },
        "new_failures": failures,
        "regressions": regressions,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    data, prior = dev.baseline()
    cohort = data["retained"]
    before, old = load(args.before, prior, cohort)
    after, new = load(args.after, prior, cohort)
    print(json.dumps({"before": before, "after": after, **compare(old, new, cohort)}, indent=2))


if __name__ == "__main__":
    main()
