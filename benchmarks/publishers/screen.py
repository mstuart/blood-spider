"""Screen the publisher archive offline, before any reader sees a page."""

import argparse
import json
import re
import sys
import tarfile
from collections import Counter
from hashlib import sha1
from pathlib import Path
from urllib.parse import urlsplit

from lxml.etree import ParserError

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from regions import screen as regions
from regions.screen import news, old
from webmain.run import digest, require, tokens

REV = "cf3e2959ffc4fde13e0714d2b6d50c2bd220ed3b"
PIN = "2d117b7a911fc732cf8fecad6f3751b966eb0f7ab8932d46673c2decb80df8fd"
COUNT = 424
SIZE = 169_783_571
PRIOR = {**regions.PRIOR, "regions": regions.COUNT}
LABELS = "news_articles.json"
FOLDER = f"article-extraction-dataset-{REV}/"


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def fingerprint(files):
    triples = []
    for name, data in sorted(files.items()):
        # Reproduce Git's blob IDs for a content pin independent of tar headers.
        blob = sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()
        triples.append([name, blob, len(data)])
    return digest(json.dumps(triples, ensure_ascii=False, separators=(",", ":")))


def source(path):
    files = {}
    total, expanded = 0, 0
    with tarfile.open(path, mode="r|gz") as archive:
        for i, member in enumerate(archive):
            expanded += member.size
            require(i < 500 and expanded <= 200_000_000, "oversized archive")
            require(member.name == FOLDER[:-1] or member.name.startswith(FOLDER), "wrong archive")
            name = member.name[len(FOLDER):]
            if member.isdir() or (name != LABELS and not name.startswith("html/")):
                continue
            total += member.size
            require(member.isfile() and name not in files and total <= SIZE, "invalid archive member")
            files[name] = archive.extractfile(member).read()
    require(len(files) == COUNT + 1 and total == SIZE and fingerprint(files) == PIN, "source changed")
    records = json.loads(files.pop(LABELS), object_pairs_hook=unique)
    yield from pair(files, records)


def pair(files, records):
    require(isinstance(records, list) and len(records) == len(files), "wrong article count")
    order = []
    for row in records:
        require(isinstance(row, dict) and all(isinstance(row.get(k), str)
                for k in ("html_file", "link", "text")), "invalid record")
        require(re.fullmatch("[a-f0-9]{32}", row["html_file"]), "invalid filename")
        order.append("html/" + row["html_file"] + ".html")
    require(set(order) == files.keys(), "article files do not correspond one-to-one")
    for name, row in zip(order, records, strict=True):
        yield digest(name), row["link"], files[name], row["text"]


def commitment(site, raw, text, words):
    return [site, digest(raw), digest(raw.decode()), digest(text), news.commitment(words), len(words)]


def inspect(matches, key, url, raw, text):
    failures = matches.excluded[key]
    words = tokens(text)
    if len(words) < 36:
        failures.add("short reference")
    try:
        parsed = urlsplit(url)
        site = old.audit.site(parsed.hostname) if parsed.scheme in ("https", "http") else None
    except (ValueError, UnicodeError):
        site = None
    matches.add(key, site, key, raw, words)
    if not site:
        failures.add("missing site")
    try:
        raw.decode()
        links, sites, doc = old.audit.ids(raw, url)
        for link in links:
            matches.indexes["url"][link].add(key)
        if not site or sites != {site}:
            failures.add("missing or conflicting site")
        body = regions.body_words(doc)
        if not body or (len(words) >= 36 and not news.supported(words, body)):
            failures.add("low source support")
        return commitment(digest(site or ""), raw, text, words), body
    except (ParserError, UnicodeError):
        failures.add("invalid source")
        return None, []


def internal_matches(matches, bodies):
    matches.copies()
    for group in matches.indexes["url"].values():
        if len(group) > 1:
            for key in group:
                matches.excluded[key].add("internal url")
    for key, (words, body) in bodies.items():
        matches.overlap(words, key)
        matches.overlap(body, key)


def prior(matches, args):
    regions.previous(matches, args)
    for _, item in regions.pages(args.full):
        raw = item["html"].encode()
        try:
            links, sites, doc = old.audit.ids(raw, item["url"])
            for node in doc.xpath("//marked-tail|//marked-text"):
                node.drop_tag()
            body = news.dom_tokens(doc)
        except ParserError:
            links, sites, _ = old.audit.ids(b"<html></html>", item["url"])
            body = []
        for link in links:
            for key in matches.indexes["url"].get(link, ()):
                matches.flag(key, "url")
        matches.previous(sites, raw, "", body)
        matches.overlap(regions.gold(item["main_html"]))


def audit(args):
    require(sys.version_info[:2] == (3, 12), "use Python 3.12")
    old.checked_versions()
    matches = news.Overlap()
    rows, bodies = {}, {}
    for key, url, raw, text in source(args.source):
        row, body = inspect(matches, key, url, raw, text)
        rows[key] = row
        bodies[key] = (tokens(text), body)
    internal_matches(matches, bodies)
    del bodies
    prior(matches, args)
    matches.propagate()
    excluded = {k: sorted(v) for k, v in matches.excluded.items() if v}
    kept = {k: row for k, row in rows.items() if k not in excluded}
    require(len(kept) + len(excluded) == COUNT and all(kept.values()), "incomplete audit")
    return {
        "source": PIN,
        "revision": REV,
        "prior": PRIOR,
        "protocol": digest((HERE / "PROTOCOL.md").read_bytes()),
        "audit": digest(Path(__file__).read_bytes()),
        "columns": ["site_sha256", "raw_sha256", "input_sha256", "text_sha256", "words_sha256", "tokens"],
        "retained": kept,
        "commitment": news.commitment(kept),
        "excluded": excluded,
    }


def inputs(path, data):
    remaining = set(data["retained"]) | set(data["excluded"])
    for key, _, raw, text in source(path):
        require(key in remaining, "unknown article")
        remaining.remove(key)
        if key in data["retained"]:
            words = tokens(text)
            row = data["retained"][key]
            require(row == commitment(row[0], raw, text, words), "article content changed")
            yield key, raw.decode(), words
    require(not remaining, "article missing")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("source", "full", "webmain", "archive", "articles", "snippets",
                   "readability", "dragnet", "wcxb", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    require(not args.output.exists(), "choose a new output path")
    data = audit(args)
    kept = data["retained"]
    print(len(kept), "pages on", len({record[0] for record in kept.values()}), "sites", data["commitment"])
    print("Exclusions", Counter(reason for flags in data["excluded"].values() for reason in flags))
    with args.output.open("x") as f:
        json.dump(data, f, sort_keys=True, indent=2)
        f.write("\n")
