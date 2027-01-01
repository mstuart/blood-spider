"""Reconcile the current executable and each result with the published 0.70 run.

Run after the individual protocol verifiers. Both builds use the same version
string, so always compare digests. All inputs are scores or counts.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "guides65"))
import article_next as articles
from streams import digest, require

BEFORE = "7c93d5d1265981f6bae3432dda66d6689438f5e1a714ede3c1a781cfb41e66e9"
AFTER = "b88acec9c4a058a658646dc522cff09445452e91d50f95d2f2516309664723c8"


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=articles.eff.ex.unique)


def check_articles():
    fixtures, prior, previous = articles.archive()
    pages = {k: v for group in fixtures.values() for k, v in group.items()}

    def replies(path, sha):
        data = read(path)
        require(data["identity"] == articles.identity(previous, sha), "unexpected reader")
        rows = articles.a.reconstruct(data["changes"], pages, prior["default"], prior["trafilatura"])
        require(articles.a.timing(data["passes"], rows) == data["summary"]["timing"], "timing drift")
        return rows

    before = replies(HERE.parent / "guides65/article70.json", BEFORE)
    after = replies(HERE / "articles.json", AFTER)
    require(before["trafilatura"] == after["trafilatura"], "peer drift")
    for name in articles.a.s.MODES:
        for group, keys in fixtures.items():
            changes = [(before[name][k], after[name][k]) for k in keys if before[name][k] != after[name][k]]
            print(name, group, len(changes), "changed")
            for start, metric in [(0, "words"), (3, "four-token sequences")]:
                delta = [articles.cohorts.outcome(y[start:]) - articles.cohorts.outcome(x[start:]) for x, y in changes]
                print(metric, "wins", sum(d > 0 for d in delta), "losses", sum(d < 0 for d in delta),
                      "matched change", sum(y[start] - x[start] for x, y in changes),
                      "extra change", sum(y[start+1] - x[start+1] for x, y in changes))
    repeat = read(HERE / "replay.json")
    require(repeat["spider"] == dict(version="spider 0.70.0", sha256=AFTER), "replay build drift")
    require(set(repeat["ids"]) == set(fixtures["replay150"]), "wrong cohort")
    for name, source in [("default", "article"), ("trafilatura", "trafilatura")]:
        require(repeat["rows"][source] == [after[name][k] for k in repeat["ids"]], "replay drift")

    native = read(HERE / "go.json")
    require(native["spider"] == repeat["spider"] and native["ids"] == repeat["ids"]
            and native["rows"]["article"] == repeat["rows"]["article"], "Go comparison drift")
    # The native comparison also publishes an aggregate four-token score.
    # Here each page gets one vote, as in the 775-article experiment.
    for name, rows in (repeat["rows"] | native["rows"]).items():
        word = float(sum(map(articles.cohorts.outcome, rows)) / len(rows))
        four = articles.cohorts.four_per_page(rows)
        print(name, "150 articles, page mean", word, four, "empty", sum(v[0]+v[1] == 0 for v in rows),
              "errors", sum(v[-2] == "error" for v in rows))


def check_mixed():
    report = read(HERE / "mixed.json")
    require(report["identity"]["binary_sha256"] == dict(before=BEFORE, after=AFTER), "wrong mixed builds")
    for name, group in report["groups"].items():
        changes = group["changes"]
        require(not changes["before"] and not changes["trafilatura"], "mixed baseline drift")
        print(name, len(changes["after"]), "changed")
    reference = BENCH / "regions/focus69.json"
    old = read(reference)
    old.pop("changes")
    replay = read(HERE / "regions.json")
    require(replay == dict(old, binary_sha256=AFTER, version="spider 0.70.0",
                           reference_sha256=digest(reference.read_bytes())), "region replay drift")
    timing = read(HERE / "efficiency.json")
    require(timing["binary_sha256"] == AFTER and not timing["spider_changes"], "region timing drift")


if __name__ == "__main__":
    check_articles()
    check_mixed()
