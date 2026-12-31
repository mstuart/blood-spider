"""Build a disjoint domain split for WebMainBench 545, without scoring any reader."""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ("wcxb", "unseen")]
import audit
import prepare
from audit import digest, require
from quality.run import checked_versions

PIN = "0efaa4b49a45e320a27fe6e5a0b6aad5b57259fc3321ac3448519cacc74c537e"
SALT = "spider/webmain/1/"


def pages(path):
    require(digest(path.read_bytes()) == PIN, "wrong WebMainBench release")
    seen = set()
    with path.open("rb") as corpus:
        for line in corpus:
            page = json.loads(line)
            key = digest(page["track_id"])
            require(key not in seen, "repeated ID")
            seen.add(key)
            yield key, page
    require(len(seen) == 545, "wrong page count")


def select(args):
    checked_versions()
    rows = {}
    problems = defaultdict(set)
    indexes = {k: defaultdict(set) for k in ("url", "site", "html", "reference", "phrase")}
    sizes = {}
    for key, row in pages(args.corpus):
        raw = row["html"].encode()
        links, domains, _ = audit.ids(raw, row["url"])
        actual = audit.extract_domain(row["url"] or "")
        if not actual or domains != {actual}:
            problems[key].add("missing or ambiguous site")
        words = prepare.normalize(row["groundtruth_content"])
        if not words:
            problems[key].add("empty reference")
        for link in links:
            indexes["url"][link].add(key)
        for site in domains:
            indexes["site"][site].add(key)
        indexes["html"][digest(raw)].add(key)
        indexes["reference"][digest(" ".join(words))].add(key)
        phrases = set(prepare.pieces(words, 12))
        for phrase in phrases:
            indexes["phrase"][phrase].add(key)
        sizes[key] = len(phrases)
        rows[key] = [digest(actual or ""), digest(raw), digest(row["groundtruth_content"])]

    counts = Counter()

    def probe(source, url, raw, reference, current=None):
        counts[source] += 1

        def flag(index, value):
            for key in indexes[index].get(value, ()):
                if key != current:
                    problems[key].add(source + " " + index)

        flag("html", digest(raw))
        links, sites, doc = audit.ids(raw, url)
        for link in links:
            flag("url", link)
        if not current:
            for site in sites:
                flag("site", site)

        def text(value):
            tokens = prepare.normalize(value)
            if not tokens:
                return
            flag("reference", digest(" ".join(tokens)))
            hits = Counter()
            for phrase in {p for p in prepare.pieces(tokens, 1) if p in indexes["phrase"]}:
                hits.update(indexes["phrase"][phrase])
            for key, n in hits.items():
                if key != current and n >= 3 and 2 * n >= sizes[key]:
                    problems[key].add(source + " phrases")

        if reference:
            text(reference)
        for node in doc.xpath("//script|//style|//noscript|//template"):
            node.drop_tree()
        text(" ".join(doc.itertext()))

    prior = set()
    for source, url, raw, ref in audit.legacy(args):
        if source == "earlier":
            prior.add(digest(raw))
        probe(source, url, raw, ref)
    known = set.union(*prepare.readability.previous_inputs().values())
    known.update(row[1] for row in json.loads(prepare.readability.RESULTS.read_bytes())["pages"])
    require(prior == known and len(known) == 1333, "earlier inputs changed")
    for source, _, _, url, ref, raw, _ in audit.wcxb(args.wcxb):
        probe(source, url, raw, ref)
    for key, row in pages(args.corpus):
        probe("same set", row["url"], row["html"].encode(), row["groundtruth_content"], key)
    require(
        counts == {"earlier": 1333, "dragnet": 500, "dev": 1497, "test": 511, "same set": 545},
        "incomplete comparison",
    )
    contaminated = {rows[key][0] for key in problems}
    groups = {"development": {}, "reserve": {}}
    for key, record in rows.items():
        site = record[0]
        if site in contaminated:
            if key not in problems:
                problems[key].add("another page on this site excluded")
            continue
        group = "development" if digest(SALT + site)[0] < "8" else "reserve"
        groups[group][key] = record
    return {
        "corpus": PIN,
        "wcxb": audit.REV,
        "counts": dict(counts),
        "groups": groups,
        "excluded": {key: sorted(flags) for key, flags in problems.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("articles", "snippets", "readability", "wcxb", "dragnet", "corpus", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    data = select(args)
    for name, rows in data["groups"].items():
        print(name, len(rows), len({r[0] for r in rows.values()}), "sites")
    print("Excluded", len(data["excluded"]))
    with args.output.open("x") as out:
        json.dump(data, out, indent=2, sort_keys=True)
        out.write("\n")
