"""Replay a 15-file review budget on verified WCXB counts. No page text needed."""

import json
import sys
from collections import defaultdict
from math import fsum
from pathlib import Path
from random import Random
from statistics import fmean, quantiles

BENCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCH))
from wcxb.boundaries import check
from wcxb.guides65 import go_peer
from wcxb.guides65.cohorts import outcome
from wcxb.run import DRAWS, SEED, manifest, require

BUDGET = 15


def load(readers, native, expected):
    data = go_peer.reference(BENCH / "wcxb" / readers)
    require(data["spider"]["sha256"] == expected, "wrong Spider build")
    go = check.read(BENCH / "wcxb" / native)
    require(go["summary"] == go_peer.summarize(go, data), "Go comparison drift")
    return data["rows"] | {"go": go["rows"]["go"]}


def words(row):
    return row[0] + row[1]


def error(row):
    return row[-2] not in ("ok", "abstain", "empty")


def priority(article, prose):
    # Same stable order as examples/review_articles.py. Only lengths and statuses enter.
    if error(article) or error(prose):
        return 2, 0
    a, p = words(article), words(prose)
    if a == p == 0:
        return 1, 0
    return 0, abs(a - p) / max(a, p)


def intervals(ranked, shortest, loss):
    # Sort repeated draws by their original rank to preserve manifest order on ties.
    sites = defaultdict(list)
    for i, (domain, *_) in enumerate(manifest().values()):
        sites[domain].append(i)
    clusters = list(sites.values())
    rng = Random(SEED)
    positions = [{page: rank for rank, page in enumerate(order)} for order in (ranked, shortest)]
    shares, differences = [], []
    for _ in range(DRAWS):
        sample = [i for site in rng.choices(clusters, k=len(clusters)) for i in site]
        total = fsum(loss[i] for i in sample)
        a, b = (fsum(loss[i] for i in sorted(sample, key=rank.get)[:BUDGET]) / total
                for rank in positions)
        shares.append(a)
        differences.append(a - b)

    def bounds(values):
        q = quantiles(values, n=40, method="inclusive")
        return [q[0], q[-1]]

    return dict(queue=bounds(shares), queue_minus_shortest=bounds(differences))


def report(rows):
    article, prose = rows["article"], rows["prose"]
    pages = range(len(article))
    ranked = sorted(pages, key=lambda i: priority(article[i], prose[i]), reverse=True)
    shortest = sorted(pages, key=lambda i: words(article[i]))
    first, rest = ranked[:BUDGET], ranked[BUDGET:]
    result = {}
    for name, values in rows.items():
        counts = dict(empty=sum(not error(r) and not words(r) for r in values),
                      errors=sum(map(error, values)))
        for group, indices in (("first", first), ("rest", rest), ("all", pages)):
            counts[group] = dict(word=fmean(outcome(values[i]) for i in indices),
                                 four=fmean(outcome(values[i][3:6]) for i in indices))
        result[name] = counts

    def word_counts(indices):
        return dict(missed=sum(article[i][2] for i in indices), extra=sum(article[i][1] for i in indices))

    losses = [[float(1 - outcome(r[start:start + 3])) for r in article] for start in (0, 3)]

    def share(indices, pool=pages):
        return {name: fsum(loss[i] for i in indices) / fsum(loss[i] for i in pool)
                for name, loss in zip(("word", "four"), losses, strict=True)}

    both = [i for i in ranked if words(article[i]) and words(prose[i])]
    selected = [i for i in first if i in both]
    delta = [outcome(article[i]) - outcome(prose[i]) for i in first]
    return dict(readers=result, budget=BUDGET, first=word_counts(first),
                shortest=word_counts(shortest[:BUDGET]), all=word_counts(pages),
                queue_share=share(first), shortest_share=share(shortest[:BUDGET]),
                both_nonempty=dict(pages=len(both), selected=len(selected), share=share(selected, both)),
                article_vs_prose_first=dict(wins=sum(d > 0 for d in delta), ties=delta.count(0),
                                            losses=sum(d < 0 for d in delta)),
                word_share_95=intervals(ranked, shortest, losses[0]))


if __name__ == "__main__":
    trial = load("boundaries/replay.json", "boundaries/go.json", check.AFTER)
    baseline = load("readers64/results70.json", "guides65/go70.json", check.BEFORE)
    print(json.dumps({"trial_95d4ac4": report(trial), "baseline_0.70": report(baseline)}, indent=2))
