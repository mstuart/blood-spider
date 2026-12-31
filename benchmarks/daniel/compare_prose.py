"""Verify two DAnIEL prose reports and compare each mode, after minus before."""

import argparse
import json
import sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare
import prose
from prose import first


def site_counts(pairs, cohort):
    # The sign of a site's sum equals the sign of its mean. Use exact word
    # F1 fractions here so offsetting gains and losses count as a tie.
    totals = defaultdict(Fraction)
    for key, pair in pairs.items():
        _, site, _, _, size = cohort[key]
        for name, sign in (("candidate", 1), ("previous", -1)):
            length, hits = pair[name][:2]
            totals[site] += Fraction(sign * 2 * hits, size + length)
    return {
        "better": sum(d > 0 for d in totals.values()),
        "worse": sum(d < 0 for d in totals.values()),
        "tied": sum(d == 0 for d in totals.values()),
    }


def changes(before, after, mode, cohort, old, pages):
    a = {key: row[mode] for key, row in before["rows"].items()}
    b = {key: row[mode] for key, row in after["rows"].items()}
    delta = compare.compare(a, b, cohort)
    pairs = {
        key: {"candidate": b[key], "previous": a[key], "trafilatura": old[key]["trafilatura"]}
        for key in a
    }
    # Always bootstrap all sites, including those without changed pages.
    scores = first.summarize(pairs, cohort)
    summary = delta["summary"]
    summary["site_f1_before"] = scores["readers"]["previous"]["site_f1"]
    summary["site_f1_after"] = scores["readers"]["candidate"]["site_f1"]
    summary["word"] = scores["paired"]["candidate_minus_previous"]
    summary["word_sites"] = site_counts(pairs, cohort)
    summary.pop("lost_matches")  # Separate page counts from token counts.
    for field, name in (("matched_delta", "matches"), ("extra_delta", "extras")):
        values = [row[field] for row in delta["changes"].values()]
        summary["pages_losing_" + name] = sum(d < 0 for d in values)
        summary["pages_gaining_" + name] = sum(d > 0 for d in values)
        summary[name + "_lost"] = -sum(d for d in values if d < 0)
        summary[name + "_gained"] = sum(d for d in values if d > 0)
    if pages:
        summary["changes"] = delta["changes"]
    return summary


def comparison(before, after, cohort, old, pages=False):
    result = {"pages": len(cohort), "sites": len({v[1] for v in cohort.values()})}
    for label, saved in (("before", before), ("after", after)):
        prose.verify(saved, cohort, old)
        result[label] = {k: saved[k] for k in ("version", "binary_sha256", "inputs_sha256")}
    for mode in prose.MODES:
        result[mode] = changes(before, after, mode, cohort, old, pages)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--pages", action="store_true", help="include per-page changes by digest")
    args = parser.parse_args()
    data, old = prose.dev.baseline()
    before, after = [json.loads(path.read_bytes(), object_pairs_hook=first.unique)
                     for path in (args.before, args.after)]
    print(json.dumps(comparison(before, after, data["retained"], old, args.pages), indent=2))


if __name__ == "__main__":
    main()
