"""Describe all previously measured WCXB article groups without dropping empty replies."""

import argparse
import json
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import peer
import replay
from replay import batch, require, score, second


def outcome(row):
    hit, extra, missed = row[:3]
    return Fraction(2 * hit, 2 * hit + extra + missed) if hit else Fraction()


def four_per_page(rows):
    """Score each page equally. Empty replies and errors contribute zero."""
    require(bool(rows), "empty article set")
    return float(sum(outcome(row[3:6]) for row in rows) / len(rows))


def compare(fixtures, readers, *, page_scores=False):
    rows = readers["spider"]
    require(all(len(v) == len(fixtures) for v in readers.values()), "missing article")
    out = {}
    for key in ("previous", "trafilatura"):
        counts = Counter()
        for a, b in zip(rows, readers[key], strict=True):
            require(a[0] + a[2] == b[0] + b[2] and a[3] + a[5] == b[3] + b[5], "different references")
            delta = outcome(a) - outcome(b)
            counts["win" if delta > 0 else "loss" if delta < 0 else "tie"] += 1
        out[key] = {k: counts[k] for k in ("win", "tie", "loss")}
    result = dict(pages=len(rows), domains=len({row[0] for row in fixtures.values()}),
                scores={k: second.summary(v, fixtures) for k, v in readers.items()}, word_f1_by_page=out)
    if page_scores:
        result["mean_page_four_f1"] = {k: four_per_page(v) for k, v in readers.items()}
    return result


def combine(groups, *, page_scores=False):
    fixtures = {}
    sites = set()
    readers = {k: [] for k in ("spider", "previous", "trafilatura")}
    individual = {}
    for group, (pages, texts) in groups.items():
        require(not (fixtures.keys() & pages.keys()), "repeated article across groups")
        domains = {row[0] for row in pages.values()}
        require(not (sites & domains), "shared domain across groups")
        sites.update(domains)
        individual[group] = compare(pages, texts, page_scores=page_scores)
        fixtures.update(pages)
        for k in readers:
            readers[k].extend(texts[k])
    pooled = compare(fixtures, readers, page_scores=page_scores)
    paired = {("candidate" if k == "spider" else k): dict(rows=v, scores=pooled["scores"][k]) for k, v in readers.items()}
    pooled["intervals"] = second.intervals(fixtures, paired)
    return dict(groups=individual, pooled=pooled)


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=batch.eff.ex.unique)


def report(directory, reference, previous, pair="65-66"):
    cohorts = replay.cohorts()
    versions = replay.PAIRS[pair]
    candidate = pair.split("-")[1]
    recorded = read(directory / f"results{candidate}.json")
    require(recorded["summary"] == replay.summarize(recorded, cohorts, versions), "invalid two-version run")
    timed = read(directory / f"peer{candidate}.json")
    require(timed["summary"] == peer.summarize(timed, cohorts, recorded), "invalid paired run")
    require(timed["spider"] == reference["spider"] and previous["spider"] == recorded["binaries"]["previous"],
            "binary mismatch between article groups")
    for data in (previous, reference):
        require(data["summary"] == batch.summarize(data), "invalid 150-page reference")
    sources = {}
    for name, (pages, _, _) in cohorts.items():
        current = timed["groups"][name]
        require(list(pages) == current["ids"], "changed peer order")
        sources[name] = (pages, {**current["rows"], "previous": recorded["groups"][name]["rows"]["previous"]})
    labels = score.archived()["snippet_totals"]
    pages = {key: [values[0], *label] for (key, values), label in zip(score.manifest().items(), labels, strict=True)}
    sources["replay150"] = (pages, dict(spider=reference["rows"]["article"],
                                        previous=previous["rows"]["article"],
                                        trafilatura=reference["rows"]["trafilatura"]))
    return dict(wcxb=score.REV, binaries=recorded["binaries"], **combine(sources, page_scores=int(candidate) >= 68))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", type=Path)
    action.add_argument("--verify", type=Path)
    cli.add_argument("--directory", type=Path, default=HERE)
    cli.add_argument("--pair", choices=tuple(k for k in replay.PAIRS if k != "64-65"), default="65-66")
    cli.add_argument("--reference", type=Path)
    cli.add_argument("--previous", type=Path)
    args = cli.parse_args()
    earlier, current = args.pair.split("-")
    base = HERE.parent / "readers64"
    data = report(args.directory, read(args.reference or base / f"results{current}.json"),
                  read(args.previous or base / f"results{earlier}.json"), args.pair)
    if args.write:
        with args.write.open("x") as out:
            print(json.dumps(data, indent=2), file=out)
    else:
        require(read(args.verify) == data, "article comparison changed")
    print(json.dumps(data["pooled"], indent=2))


if __name__ == "__main__":
    main()
