"""Prepare the unseen-domain WCXB article subset. Does not run any readers."""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from courlan import extract_domain
from lxml.html import HTMLParser, document_fromstring

sys.path.insert(0, str(Path(__file__).resolve().parent))
from source import REV, require, wcxb


def digest(value):
    return sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def site(host):
    if host:
        return extract_domain("https://" + host.encode("idna").decode().lower())
    return None


def ids(html, explicit):
    from prepare import url_key

    doc = document_fromstring(html, parser=HTMLParser(encoding="utf-8", no_network=True))
    addresses = doc.xpath('//link[@rel="canonical"]/@href | //meta[@property="og:url"]/@content')
    urls = set()
    for url in [explicit, *addresses]:
        if not url:
            continue
        try:
            host, path = url_key(url)
            if host:
                urls.add((host.encode("idna").decode().lower(), path))
        except (ValueError, UnicodeError):
            continue
    sites = {site(host) for host, _ in urls}
    if not explicit:
        links = Counter()
        for url in doc.xpath("//a/@href"):
            if not url.startswith(("http://", "https://", "//")):
                continue
            try:
                links[site(urlsplit(url).hostname)] += 1
            except (ValueError, UnicodeError):
                continue
        sites.update(k for k, n in links.items() if n >= 2)
    sites.discard(None)
    return urls, sites, doc


def legacy(args):
    import prepare

    for url, html, reference in prepare.prior(args.articles, args.snippets, args.readability):
        yield "earlier", url, html.encode(), reference
    meta = prepare.labels(args.dragnet)
    for key, html in prepare.files(args.dragnet, "html"):
        yield "dragnet", meta[key]["url"], html.encode(), meta[key]["text"]


def audit(args):
    import prepare
    from quality.run import checked_versions

    checked_versions()
    articles = {}
    phrases = defaultdict(set)
    totals = {}
    urls = defaultdict(set)
    sites = defaultdict(set)
    inputs = defaultdict(set)
    references = defaultdict(set)
    reasons = defaultdict(set)
    test_digests = {}
    dev_ids = set()
    test_ids = set()
    seen = Counter()

    for split, key, kind, url, ref, raw, truth in wcxb(args.wcxb):
        raw.decode("utf-8")
        require(kind is not None, "missing page type")
        if split == "dev":
            dev_ids.add(key)
            continue
        test_ids.add(key)
        test_digests[key] = digest(raw)
        if kind != "article":
            continue
        normalized = prepare.normalize(ref)
        tokens = len(re.findall(r"\w+", ref.lower()))
        domain = extract_domain(url or "")
        links, hosts, _ = ids(raw, url)
        if not tokens:
            reasons[key].add("empty reference")
        if not domain:
            reasons[key].add("missing domain")
        articles[key] = [digest(domain or ""), digest(raw), digest(truth), digest(ref), tokens]
        for link in links:
            urls[link].add(key)
        for host in hosts:
            sites[host].add(key)
        inputs[digest(raw)].add(key)
        if normalized:
            references[digest(" ".join(normalized))].add(key)
        chunks = set(prepare.pieces(normalized, 12))
        totals[key] = len(chunks)
        for chunk in chunks:
            phrases[chunk].add(key)

    def flag(keys, source, reason, current):
        for key in keys:
            if current != key:
                reasons[key].add(source + " " + reason)

    def check_words(words, source, current):
        if not words:
            return
        flag(references.get(digest(" ".join(words)), ()), source, "normalized text", current)
        shared = Counter()
        for chunk in {fragment for fragment in prepare.pieces(words, 1) if fragment in phrases}:
            shared.update(phrases[chunk])
        candidates = {key for key, n in shared.items() if n >= 3 and 2 * n >= totals[key]}
        flag(candidates, source, "shared phrases", current)

    dev_digests = set()
    old_digests = set()

    def ingest(source, url, html, ref, current=None):
        seen[source] += 1
        sha = digest(html)
        if source == "dev":
            dev_digests.add(sha)
        if source == "earlier":
            old_digests.add(sha)
        links, hosts, doc = ids(html, url)
        flag(inputs.get(sha, ()), source, "input", current)
        for link in links:
            flag(urls.get(link, ()), source, "url", current)
        if source != "test":
            for host in hosts:
                flag(sites.get(host, ()), source, "domain", current)
        if ref:
            check_words(prepare.normalize(ref), source, current)
        for tag in doc.xpath("//script|//style|//noscript|//template"):
            tag.drop_tree()
        check_words(prepare.normalize(" ".join(doc.itertext())), source, current)

    for source, url, html, ref in legacy(args):
        ingest(source, url, html, ref)
    old = set.union(*prepare.readability.previous_inputs().values())
    old.update(r[1] for r in json.loads(prepare.readability.RESULTS.read_bytes())["pages"])
    require(old_digests == old and len(old) == 1333, "legacy data changed")
    for split, key, _, url, ref, raw, _ in wcxb(args.wcxb):
        ingest(split, url, raw, ref, key if split == "test" else None)

    require(dict(seen) == {"earlier": 1333, "dragnet": 500, "dev": 1497, "test": 511}, "coverage")
    require(len(articles) == 257, "article count")
    selected = {key: row for key, row in articles.items() if not reasons[key]}
    matches = Counter(reason for issues in reasons.values() for reason in issues)
    first = Counter()
    for key, issues in reasons.items():
        if issues:
            priority = (
                "dev input",
                "missing domain",
                "empty reference",
                "dev url",
                "dev shared phrases",
                "dev normalized text",
                "dev domain",
                "earlier domain",
                "dragnet domain",
            )
            first[next((r for r in priority if r in issues), min(issues))] += 1
    return {
        "wcxb": REV,
        "counts": dict(seen),
        "shared_dev_test_ids": len(test_ids & dev_ids),
        "test_inputs_also_in_dev": sum(h in dev_digests for h in test_digests.values()),
        "test_articles": len(articles),
        "matches": dict(sorted(matches.items())),
        "exclusions": dict(sorted(first.items())),
        "excluded_ids": {k: sorted(reasons[k]) for k in sorted(reasons) if reasons[k]},
        "retained": len(selected),
        "domains": len({row[0] for row in selected.values()}),
        "columns": [
            "domain_sha256",
            "input_sha256",
            "label_file_sha256",
            "main_content_sha256",
            "lowercase_words",
        ],
        "rows": selected,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for opt in ("benchmarks", "wcxb", "dragnet", "articles", "snippets", "readability", "output"):
        ap.add_argument("--" + opt, type=Path, required=True)
    args = ap.parse_args()
    sys.path.insert(0, str(args.benchmarks.resolve() / "unseen"))
    data = audit(args)
    with args.output.open("x") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")
    print({k: v for k, v in data.items() if k not in ("excluded_ids", "rows")})
