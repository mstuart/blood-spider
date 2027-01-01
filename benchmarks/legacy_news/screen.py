"""Select a local research cohort offline. Publish only aggregate counts and a manifest digest."""

import argparse
import json
import os
import re
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from publishers import screen as pub
from technical import compare, overlap
from technical import screen as technical
from webmain.run import digest, require, tokens

news = pub.news
audit = pub.old.audit
LIMIT = 8 * 1024**2
MIN_WORDS = 40
PRIOR = {**overlap.PRIOR, "technical": 46}
COLUMNS = ["site_sha256", "raw_sha256", "input_sha256", "text_sha256", "words_sha256", "tokens", "utf8_bytes"]
SHA = re.compile("[0-9a-f]{64}")


def add_args(parser):
    for option in ("blobs", "ispras", "publishers", "full", "webmain", "archive", "articles",
                   "snippets", "readability", "dragnet", "wcxb"):
        parser.add_argument("--" + option, type=Path, required=True)


def prior(matches, args):
    """Include rejected technical sources, even where no HTML pair was available."""
    counts = overlap.prior(matches, args)  # Includes the additional Rust site rule.
    manifest, _ = compare.select()
    trees = technical.metadata("trees.json")
    sources = technical.metadata("sources.json")
    sites = {audit.site(source["domain"]) for source in sources}
    require(len(sites) == 3 and None not in sites, "incomplete technical sites")
    seen = set()
    for key, paths, url, raw, text, reason in technical.candidates(args.blobs):
        require(key not in seen and paths == manifest["paths"].get(key), "wrong technical source")
        seen.add(key)
        i, path, _ = paths
        site = audit.site(sources[i]["domain"])
        source = technical.blob(args.blobs, trees[i]["source"][path])
        matches.previous({site}, source, source.decode(), [])
        if reason:
            require(manifest["excluded"].get(key) == [reason], "technical exclusion changed")
        else:
            row = pub.commitment(digest(site), raw, text, tokens(text))
            require(row == manifest["retained"].get(key), "technical article changed")
        links, domains, doc = audit.ids(raw or b"<html></html>", url)
        for link in links:
            for candidate in matches.indexes["url"].get(link, ()):
                matches.flag(candidate, "url")
        if raw:
            matches.previous(domains, raw, text, news.dom_tokens(doc))
    require(seen == manifest["paths"].keys() and {**counts, "technical": len(seen)} == PRIOR,
            "incomplete prior audit")


def site_for(url):
    try:
        parsed = urlsplit(url)
        if parsed.scheme in ("http", "https"):
            return audit.site(parsed.hostname)
    except (ValueError, UnicodeError):
        pass
    return None


def record(site, raw, encoded, text, words):
    return [digest(site or ""), digest(raw), digest(encoded), digest(text),
            news.commitment(words), len(words), len(encoded)]


def candidate(matches, key, url, raw, html, text):
    encoded, words = html.encode(), tokens(text)
    # Inspect the actual UTF-8 input, even when the stored bytes use another encoding.
    if len(encoded) <= LIMIT:
        row, body = pub.inspect(matches, key, url, encoded, text)
    else:
        matches.add(key, site_for(url), key, encoded, words)
        matches.excluded[key].add("oversized source")
        row, body = None, []
    if row is None:
        links, _, _ = audit.ids(b"<html></html>", url)
        for link in links:
            matches.indexes["url"][link].add(key)
    if len(words) < MIN_WORDS:
        matches.excluded[key].add("short reference")
    matches.indexes["html"][digest(raw)].add(key)
    return record(matches.sites[key], raw, encoded, text, words), (words, body)


def summary(kept, excluded):
    reasons = Counter(reason for flags in excluded.values() for reason in flags)
    return dict(candidates=len(kept) + len(excluded), retained=len(kept),
                sites=len({row[0] for row in kept.values()}), excluded=len(excluded),
                reasons=dict(sorted(reasons.items())), prior=PRIOR)


def filter_pages(iterable, args):
    matches = news.Overlap()
    rows, bodies = {}, {}
    for key, url, raw, html, text in iterable:
        require(SHA.fullmatch(key) and key not in rows, "invalid or repeated candidate key")
        rows[key], bodies[key] = candidate(matches, key, url, raw, html, text)
    pub.internal_matches(matches, bodies)
    del bodies
    prior(matches, args)
    matches.propagate()
    excluded = {k: sorted(flags) for k, flags in matches.excluded.items() if flags}
    kept = {k: row for k, row in rows.items() if k not in excluded}
    require(rows and len(kept) + len(excluded) == len(rows), "incomplete screen")
    keys = list(kept)
    data = dict(audit=digest(Path(__file__).read_bytes()), columns=COLUMNS,
                summary=summary(kept, excluded), retained=kept, excluded=excluded,
                commitment=news.commitment(kept), order=news.commitment(keys))
    return data, keys


def load(path):
    """Validate a private manifest. The public file digest binds it to the frozen run."""
    data = json.loads(path.read_bytes(), object_pairs_hook=pub.unique)
    require(data["audit"] == digest(Path(__file__).read_bytes()) and data["columns"] == COLUMNS,
            "screen changed")
    kept, excluded = data["retained"], data["excluded"]
    require((kept or excluded) and kept.keys().isdisjoint(excluded)
            and all(SHA.fullmatch(key) for key in kept.keys() | excluded.keys()), "invalid partition")
    for row in kept.values():
        require(len(row) == len(COLUMNS) and all(SHA.fullmatch(h) for h in row[:5])
                and type(row[5]) is int and row[5] >= MIN_WORDS
                and type(row[6]) is int and 0 < row[6] <= LIMIT, "invalid retained row")
    require(all(isinstance(flags, list) and flags and flags == sorted(set(flags))
                and all(isinstance(f, str) and f for f in flags) for flags in excluded.values()),
            "invalid exclusion")
    require(data["commitment"] == news.commitment(kept) and data["order"] == news.commitment(list(kept))
            and data["summary"] == summary(kept, excluded), "screen commitments changed")
    return data


def inputs(iterable, data):
    """Replay retained pages in archive order, verifying the bytes and labels."""
    kept = data["retained"]
    remaining = kept.keys() | data["excluded"].keys()
    order = iter(kept)
    for key, url, raw, html, text in iterable:
        require(key in remaining, "unknown or repeated page")
        remaining.remove(key)
        if key in kept:
            words = tokens(text)
            require(key == next(order, None) and kept[key] == record(site_for(url), raw, html.encode(), text, words),
                    "article changed or out of order")
            yield key, html, words
    require(not remaining and data["order"] == news.commitment(list(kept)), "missing or reordered pages")


if __name__ == "__main__":
    from corpus import pages

    parser = argparse.ArgumentParser(description=__doc__)
    add_args(parser)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--screen", type=Path, required=True)
    args = parser.parse_args()
    if args.screen.resolve().is_relative_to(HERE.parents[1]):
        parser.error("keep the private manifest outside the checkout")
    require(not args.screen.exists(), "choose a new private screen path")
    require(sys.version_info[:2] == (3, 12) and version("markdown-it-py") == "4.0.0", "check interpreter")
    pub.old.checked_versions()
    data, _ = filter_pages(pages(args.source), args)
    # Preserve insertion order for replay. Never print page keys or site hashes.
    with open(args.screen, "x", encoding="utf8", opener=lambda path, flags: os.open(path, flags, 0o600)) as out:
        json.dump(data, out, indent=2)
        out.write("\n")
    print(json.dumps({**data["summary"], "manifest_sha256": digest(args.screen.read_bytes())}, sort_keys=True))
