"""Audit overlap between Dragnet and Spider's three previous article corpora."""

import argparse
import json
import sys
import tarfile
import tomllib
import unicodedata
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from articles import run as articles
from readability import run as readability
from snippets import run as snippets

MANIFEST = Path(__file__).with_name("manifest.json")
REVISION = "5d97da4c3c5cf775fa02794b84d31786b8d51d3a"
ARCHIVES = {
    "html": "eb80881cef7cbc7ad0086d0c2ac9aacf95d27f223fa66821457bad4b39ff39b7",
    "meta": "5e971b3ba9616876a1a648727d40283b2768c23531a14aca9b6451aa5e6c16d2",
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def files(root, name):
    path = root / (name + ".tar.gz")
    check(sha256(path.read_bytes()).hexdigest() == ARCHIVES[name], f"unexpected archive {path}")
    ext = ".html" if name == "html" else ".toml"
    seen = set()
    with tarfile.open(path, "r:gz") as archive:
        for entry in archive:
            if not entry.isfile() or not entry.name.endswith(ext):
                continue
            key = Path(entry.name).stem
            check(key not in seen, "duplicate page ID")
            seen.add(key)
            yield key, archive.extractfile(entry).read().decode()
    check(len(seen) == 500, "expected 500 pages")


def labels(root):
    result = {key: tomllib.loads(raw) for key, raw in files(root, "meta")}
    check(all(key == item["id"] for key, item in result.items()), "unexpected metadata ID")
    return result


def domain(host):
    # The only multi-label public suffix among Dragnet's 85 hosts is co.uk.
    count = 3 if host.endswith(".co.uk") else 2
    return ".".join(host.split(".")[-count:])


def url_key(url):
    parts = urlsplit(url)
    host = (parts.hostname or "").rstrip(".").removeprefix("www.")
    path = unquote(parts.path).casefold().rstrip("/")
    return host, path


def prior(aeb, traf, go):
    from trafilatura.utils import decode_file

    for key, item in sorted(json.loads(articles.blob(aeb, "ground-truth.json")).items()):
        yield item["url"], articles.read_html(aeb, key, True)[0], item.get("articleBody") or ""
    urls = json.loads(articles.git(traf, "cat-file", "blob", f"{snippets.REVISION}:tests/evaldata.json"))
    for url, (_, raw) in zip(sorted(urls), snippets.corpus_pages(traf), strict=True):
        yield url, decode_file(raw), ""
    _, pages = readability.inputs(go)
    for raw, expected in pages:
        yield "", raw.decode(), " ".join(readability.reference_tokens(expected))


def normalize(text):
    return articles.TOKEN.findall(unicodedata.normalize("NFKC", text).casefold())


def pieces(tokens, step):
    for i in range(0, len(tokens) - 11, step):
        yield tuple(tokens[i : i + 12])


def inspect(html, infer_site):
    from lxml.html import HTMLParser, document_fromstring

    doc = document_fromstring(html.encode(), parser=HTMLParser(encoding="utf-8", no_network=True))
    urls = doc.xpath('//link[@rel="canonical"]/@href | //meta[@property="og:url"]/@content')
    links = Counter()
    for href in doc.xpath("//a/@href") if infer_site else ():
        if href.startswith(("http://", "https://", "//")):
            try:
                links[domain(url_key(href)[0])] += 1
            except ValueError:
                continue
    for tag in doc.xpath("//script|//style|//noscript|//template"):
        tag.drop_tree()
    return urls, links, normalize(" ".join(doc.itertext()))


def audit(root, aeb, traf, go):
    data = labels(root)
    index = defaultdict(set)
    samples = {}
    refs = {}
    for key, item in data.items():
        words = normalize(item["text"])
        refs[key] = tuple(words)
        samples[key] = set(pieces(words, 12))
        for sample in samples[key]:
            index[sample].add(key)

    def similar(tokens):
        # Look up non-overlapping reference phrases at every offset of
        # this document so a shifted paragraph can still match.
        shared = Counter()
        for sample in {part for part in pieces(tokens, 1) if part in index}:
            shared.update(index[sample])
        return {key for key, count in shared.items() if count >= 3 and count * 2 >= len(samples[key])}

    urls, sites, prior_text, overlap, sources = set(), set(), set(), set(), set()
    for url, html, expected in prior(aeb, traf, go):
        sources.add(sha256(html.encode()).hexdigest())
        canonical, links, words = inspect(html, not url)
        urls.update(url_key(u) for u in [url, *canonical] if u)
        if not url:
            sites.update(site for site, n in links.items() if n >= 2)
        prior_text.add(sha256(" ".join(normalize(expected)).encode()).digest())
        prior_text.add(sha256(" ".join(words).encode()).digest())
        overlap.update(similar(words))
        if expected:
            overlap.update(similar(normalize(expected)))
    sites.update(domain(host) for host, _ in urls)
    old = readability.previous_inputs()
    old = set.union(*old.values())
    old.update(row[1] for row in json.loads(readability.RESULTS.read_bytes())["pages"])
    check(sources == old and len(sources) == 1333, "unexpected prior inputs")
    rejected = {}
    rows = {}
    seen_urls, seen_refs, seen_inputs = set(), set(), set()
    duplicates = set()
    inputs = {key: sha256(html.encode()).hexdigest() for key, html in files(root, "html")}
    check(set(inputs) == set(data), "metadata and input IDs differ")
    for key, item in sorted(data.items()):
        url = url_key(item["url"])
        site = domain(url[0])
        ref_digest = sha256(" ".join(refs[key]).encode()).digest()
        if not refs[key]:
            rejected[key] = "no reference"
        elif inputs[key] in sources or url in urls or ref_digest in prior_text or key in overlap:
            rejected[key] = "prior page"
        elif key in duplicates or url in seen_urls or ref_digest in seen_refs or inputs[key] in seen_inputs:
            rejected[key] = "duplicate"
        else:
            rows[key] = [
                sha256(site.encode()).hexdigest()[:16],
                "dev" if site in sites else "holdout",
                inputs[key],
                sha256(item["text"].encode()).hexdigest(),
                len(articles.TOKEN.findall(item["text"])),
            ]
            seen_urls.add(url)
            seen_refs.add(ref_digest)
            seen_inputs.add(inputs[key])
            duplicates.update(similar(refs[key]))
    return {"revision": REVISION, "archives": ARCHIVES, "rejected": rejected, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("dragnet", "articles", "snippets", "readability"):
        parser.add_argument("--" + opt, required=True, type=Path)
    args = parser.parse_args()
    actual = audit(args.dragnet, args.articles, args.snippets, args.readability)
    check(actual == json.loads(MANIFEST.read_bytes()), "overlap audit differs from manifest")
    print("Verified 500 Dragnet pages against 1,333 earlier inputs")
