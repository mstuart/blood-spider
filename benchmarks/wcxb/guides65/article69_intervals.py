"""Paired site bootstrap for a verified article69 report, pooled and by cohort.

Run from the repository root with --reference article69.json. Optionally use
--write NEW or --verify SAVED. No corpus, binaries or third-party packages needed.
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import article69 as a
from stream_intervals import interval

DRAWS = 10_000
PAIRS = (*a.LIVE_PAIRS, ("default", "previous"), ("resolve_streams", "previous"))


def estimates(pages, rows, draws=DRAWS):
    sites = defaultdict(list)
    for key, fixture in pages.items():
        sites[fixture[0]].append(key)
    groups = [keys for _, keys in sorted(sites.items())]
    # Keep observed scores and paired differences exact until reporting.
    scores = {name: {metric: {k: a.cohorts.outcome(reader[k][offset:]) for k in pages}
                     for metric, offset in (("word", 0), ("four", 3))}
              for name, reader in rows.items()}

    def means(metrics):
        return {metric: float(sum(values.values()) / len(pages)) for metric, values in metrics.items()}

    def compare(left, right):
        diffs = {metric: {k: scores[left][metric][k] - scores[right][metric][k] for k in pages}
                 for metric in ("word", "four")}
        clusters = []
        for keys in groups:
            word = sum(float(diffs["word"][k]) for k in keys)
            four = sum(float(diffs["four"][k]) for k in keys)
            clusters.append((len(keys), word, four))
        return dict(difference=means(diffs), interval_95=interval(clusters, draws))

    return dict(pages=len(pages), sites=len(sites),
                mean_page_f1={name: means(values) for name, values in scores.items()},
                paired={f"{x}_minus_{y}": compare(x, y) for x, y in PAIRS})


def analyze(path):
    fixtures, baseline, archived = a.s.archive()
    report = a.cohorts.read(path)
    saved = report.pop("summary")
    summary = a.summarize(report, fixtures, baseline, archived)
    a.require(a.eff.ex.commitment(saved) == a.eff.ex.commitment(summary), "article report drift")
    pages = {k: fixture for group in fixtures.values() for k, fixture in group.items()}
    rows = a.reconstruct(report["changes"], pages, baseline, archived)
    return dict(observations_sha256=summary["observations_sha256"], draws=DRAWS, seed=6800,
                groups={name: estimates(group, rows) for name, group in fixtures.items()},
                pooled=estimates(pages, rows))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reference", type=Path, required=True)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--write", type=Path)
    action.add_argument("--verify", type=Path)
    args = cli.parse_args()
    if args.write and args.write.exists():
        cli.error("use a new report path")
    result = analyze(args.reference)
    if args.verify:
        a.require(a.eff.ex.commitment(a.cohorts.read(args.verify)) == a.eff.ex.commitment(result), "interval drift")
    if args.write:
        with args.write.open("x") as out:
            print(json.dumps(result, indent=2), file=out)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
