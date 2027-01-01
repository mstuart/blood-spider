"""Resample sites, keeping articles paired. Use only the validated stream report."""

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import stream_peer as peer


def interval(groups, rounds=10_000):
    """Each sampled site contributes all its pages to both equal-page means."""
    rng = random.Random(6800)
    word, four = [], []
    for _ in range(rounds):
        n, w, f = 0, 0.0, 0.0
        for count, first, second in rng.choices(groups, k=len(groups)):
            n += count
            w += first
            f += second
        word.append(w / n)
        four.append(f / n)
    def endpoints(values):
        values.sort()
        return [values[rounds // 40 - 1], values[rounds - rounds // 40 - 1]]
    return dict(word=endpoints(word), four=endpoints(four))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--peer", type=Path, required=True)
    args = parser.parse_args()
    info, fixtures, rows = peer.reference(args.reference)
    report = peer.s.cohorts.read(args.peer)
    saved = report.pop("summary")
    computed = peer.summarize(report, info, fixtures, rows)
    peer.require(peer.eff.ex.commitment(saved) == peer.eff.ex.commitment(computed), "peer report drift")
    sites = defaultdict(list)
    for group in fixtures.values():
        for key, data in group.items():
            sites[data[0]].append(key)
    groups = []
    score = peer.s.cohorts.outcome
    for _, keys in sorted(sites.items()):
        def difference(offset):
            return sum(float(score(rows["spider"][k][offset:]) -
                             score(rows["trafilatura"][k][offset:])) for k in keys)
        groups.append((len(keys), difference(0), difference(3)))
    print(json.dumps(dict(sites=len(groups), pages=sum(g[0] for g in groups),
                          paired_interval_95=interval(groups)), indent=2))


if __name__ == "__main__":
    main()
