"""Estimate paired F1 differences from saved local_pages reports, offline.

One report compares Spider with Trafilatura. Two compare later Spider with
earlier Spider. Differences are left minus right. Resample whole sites for
descriptive 95% intervals in groups with at least ten sites.
"""

import argparse
import json
import sys
from collections import defaultdict
from math import fsum
from pathlib import Path
from random import Random
from statistics import quantiles

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diff
from score import summarize

DRAWS = 10_000
MIN_SITES = 10
MAX_SITES = 10_000
MAX_BYTES = 16 * 1024**2
SEEDS = {"article": 1400, "mixed": 6600}
METRICS = ("word", "four")


def load(path):
    try:
        if not path.is_file() or path.stat().st_size > MAX_BYTES:
            raise ValueError("expected a regular report file of at most 16 MiB")
    except OSError:
        raise ValueError("could not open report") from None
    return diff.load(path)


def bootstrap(kind, sites):
    # WCXB articles keep one vote per page, even when a site appears
    # several times in a draw. Mixed pages keep one vote per sampled site.
    clusters = []
    for site in sorted(sites):
        pages = sites[site]
        totals = [fsum(p["spider"][m] - p["trafilatura"][m] for p in pages) for m in METRICS]
        if kind == "article":
            clusters.append((len(pages), *totals))
        else:
            clusters.append((1, *(total / len(pages) for total in totals)))

    rng = Random(SEEDS[kind])
    values = {metric: [] for metric in METRICS}
    for _ in range(DRAWS):
        sample = rng.choices(clusters, k=len(clusters))
        weight, word, four = map(fsum, zip(*sample))
        values["word"].append(word / weight)
        values["four"].append(four / weight)

    result = {}
    for metric, draws in values.items():
        if kind == "article":
            bounds = quantiles(draws, n=40, method="inclusive")
            result[metric] = [bounds[0], bounds[-1]]
        else:
            draws.sort()
            result[metric] = [draws[249], draws[9749]]
    return result


def compare(before, after=None):
    rows = before["rows"]
    output = {"comparison": "spider_minus_trafilatura", "before": diff.settings(before),
              "draws": DRAWS, "summary": {}}
    if after is not None:
        # Check the original inputs, both summaries and the unchanged control
        # before using the earlier Spider as the peer for the local scorer.
        diff.diff(before, after)
        output.update(comparison="after_minus_before", after=diff.settings(after))
        rows = {key: dict(after["rows"][key], trafilatura=row["spider"])
                for key, row in rows.items()}

    groups = defaultdict(lambda: defaultdict(list))
    for key in sorted(rows):
        row = rows[key]
        groups[row["kind"]][row["site"]].append(row)
    if any(len(sites) > MAX_SITES for sites in groups.values()):
        raise ValueError(f"expected at most {MAX_SITES} sites per group")

    scores = summarize(rows.values())
    for kind, sites in groups.items():
        group = scores[kind]
        left, right = group["spider"], group["trafilatura"]
        paired = group["paired"]
        bounds = bootstrap(kind, sites) if len(sites) >= MIN_SITES else {}
        for metric in METRICS:
            paired[metric].update(difference=left[metric] - right[metric],
                                  interval_95=bounds.get(metric))
        output["summary"][kind] = {
            "pages": group["pages"], "sites": len(sites), "left": left, "right": right,
            "paired": paired, "seed": SEEDS[kind],
            "unavailable": None if bounds else f"need at least {MIN_SITES} sites",
        }
        if after is not None:
            output["summary"][kind]["trafilatura"] = before["summary"][kind]["trafilatura"]
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("after", nargs="?", type=Path)
    args = parser.parse_args(argv)
    try:
        reports = [load(args.report)]
        if args.after:
            reports.append(load(args.after))
        result = compare(*reports)
    except RecursionError:
        parser.error("invalid report nesting")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, allow_nan=False, indent=2))
    # Preserve errors in the control even when comparing two Spider builds.
    return int(any(group[reader]["errors"] for report in reports
                   for group in report["summary"].values() for reader in diff.READERS))


if __name__ == "__main__":
    sys.exit(main())
