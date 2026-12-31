"""Apply the overlap checks to a frozen, metadata-only pool. Never run a reader."""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from preselect import REV, digest, preselect, require, save

PIN = "8fc702c0edd971381b824faecc6465c9a12ac8164ed99868cf10d89075331504"


def audit(args):
    sys.path[:0] = [str(args.benchmarks / name) for name in ("wcxb", "unseen")]
    import audit as original
    import prepare
    from quality.run import checked_versions

    checked_versions()
    frozen = Path(__file__).with_name("preselection.json").read_bytes()
    require(digest(frozen) == PIN and json.loads(frozen) == preselect(args.wcxb), "pool changed")
    require(original.REV == REV, "revision mismatch")
    pool = json.loads(frozen)["rows"]
    rows = {}
    indexes = {k: defaultdict(set) for k in ("input", "reference", "url", "site", "phrase")}
    totals = {}
    issues = defaultdict(set)
    counts = Counter()
    legacy = set()
    for split, key, kind, url, ref, raw, truth in original.wcxb(args.wcxb):
        if split != "dev" or key not in pool:
            continue
        raw.decode()
        links, domains, _ = original.ids(raw, url)
        actual = original.extract_domain(url or "")
        if kind != "article" or not actual or digest(actual) != pool[key] or domains != {actual}:
            issues[key].add("ambiguous domain or type")
        words = prepare.normalize(ref)
        tokens = len(re.findall(r"\w+", ref.lower()))
        if not tokens or not words:
            issues[key].add("empty reference")
        label = json.loads(truth)["ground_truth"]
        rows[key] = [pool[key], digest(raw), digest(truth), digest(ref), tokens,
                     len(label["with"]), len(label["without"])]
        indexes["input"][digest(raw)].add(key)
        for link in links:
            indexes["url"][link].add(key)
        indexes["site"][pool[key]].add(key)
        if words:
            indexes["reference"][digest(" ".join(words))].add(key)
        phrases = set(prepare.pieces(words, 12))
        totals[key] = len(phrases)
        for phrase in phrases:
            indexes["phrase"][phrase].add(key)

    require(list(pool) == list(rows), "missing or unordered candidates")

    def ingest(source, url, raw, ref, current=None):
        counts[source] += 1
        if source == "earlier":
            legacy.add(digest(raw))

        def flag(index, value):
            for key in indexes[index].get(value, ()):
                if key != current:
                    issues[key].add(source + " " + index)

        flag("input", digest(raw))
        links, domains, doc = original.ids(raw, url)
        for link in links:
            flag("url", link)
        for site in domains:
            if current is None or digest(site) != pool[current]:
                flag("site", digest(site))

        def check_text(text):
            words = prepare.normalize(text)
            if not words:
                return
            flag("reference", digest(" ".join(words)))
            match = Counter()
            for chunk in {c for c in prepare.pieces(words, 1) if c in indexes["phrase"]}:
                match.update(indexes["phrase"][chunk])
            for key, n in match.items():
                if key != current and n >= 3 and n * 2 >= totals[key]:
                    issues[key].add(source + " phrases")

        if ref:
            check_text(ref)
        for node in doc.xpath("//script|//style|//noscript|//template"):
            node.drop_tree()
        check_text(" ".join(doc.itertext()))

    for source, url, raw, ref in original.legacy(args):
        ingest(source, url, raw, ref)
    prior = set.union(*prepare.readability.previous_inputs().values())
    prior.update(row[1] for row in json.loads(prepare.readability.RESULTS.read_bytes())["pages"])
    require(legacy == prior and len(legacy) == 1333, "earlier inputs changed")
    for split, key, _, url, ref, raw, _ in original.wcxb(args.wcxb):
        current = key if split == "dev" and key in pool else None
        ingest("pool" if current else split, url, raw, ref, current)
    require(counts == dict(earlier=1333, dragnet=500, test=511, pool=670, dev=827), "coverage")
    contaminated = {pool[key] for key in issues}
    for key, site in pool.items():
        if site in contaminated and key not in issues:
            issues[key].add("same domain as excluded page")
    groups = {"evaluation": {}, "reserve": {}}
    for key, row in rows.items():
        if key not in issues:
            group = "evaluation" if digest("blood-spider:1700:" + row[0])[0] < "8" else "reserve"
            groups[group][key] = row
    sizes = {name: [len(group), len({row[0] for row in group.values()})] for name, group in groups.items()}
    return dict(wcxb=REV, pool=PIN, counts=dict(counts), groups=sizes,
                exclusions={key: sorted(why) for key,why in issues.items()},
                matches=dict(Counter(reason for why in issues.values() for reason in why)),
                reserve_sha256=digest(json.dumps(groups["reserve"], sort_keys=True, separators=(",", ":"))),
                columns=["domain_sha256", "html_sha256", "label_sha256", "reference_sha256",
                         "words", "required_snippets", "unwanted_snippets"], rows=groups["evaluation"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("benchmarks", "wcxb", "articles", "snippets", "readability", "dragnet", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    result = audit(args)
    print(result["groups"], result["counts"], result["matches"])
    save(args.output, result)
