"""Screen WebMainBench HTML regions against all prior corpora, without running readers."""

import argparse
import gzip
import json
import re
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from lxml import html
from lxml.etree import ParserError

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from daniel import audit_sites as news
from webmain import select_pages as old
from webmain.run import digest, require, tokens

REV = "5da0972e9b58d0c7891ae75053ced97c268f52e3"
PIN = "85765fe798f07c14eb1c92945046eaa56e0da59663f70b9c498647d7dfd78884"
SIZE = 1_354_734_941
COUNT = 7_809
PRIOR = {**news.COUNTS, "daniel": sum(news.LANGUAGES.values())}
MARKERS = ("cc-select", "cc-extrastyle", "data-anno-uid", "marked-tail", "marked-text", "mark-selected")


def pages(path):
    """Verify the uncompressed stream before parsing it. Accept gzip or plain JSONL."""
    with path.open("rb") as f:
        compressed = f.read(2) == b"\x1f\x8b"
    read = gzip.open if compressed else open
    h = sha256()
    size = 0
    with read(path, "rb") as f:
        while block := f.read(1 << 20):
            size += len(block)
            require(size <= SIZE, "oversized source")
            h.update(block)
    require(size == SIZE and h.hexdigest() == PIN, "wrong source digest")
    seen = set()
    with read(path, "rb") as f:
        for line in f:
            item = json.loads(line.decode())
            require(isinstance(item["track_id"], str) and item["track_id"], "missing ID")
            key = digest(item["track_id"])
            require(key not in seen, "duplicate ID")
            seen.add(key)
            yield key, item
    require(len(seen) == COUNT, "wrong source count")


def scrub(doc):
    """Expose the same reserialized HTML to both readers, with annotation cues removed."""
    for node in doc.xpath("//style[@id]"):
        if node.get("id").casefold() == "cc-extrastyle":
            node.drop_tree()
    for node in doc.iter():
        if not isinstance(node.tag, str):
            continue
        for name in list(node.attrib):
            if name.startswith(("cc-", "data-anno-")):
                del node.attrib[name]
        if "class" in node.attrib:
            classes = node.get("class").split()
            if any(value.casefold() == "mark-selected" for value in classes):
                kept = [value for value in classes if value.casefold() != "mark-selected"]
                if kept:
                    node.set("class", " ".join(kept))
                else:
                    del node.attrib["class"]
    for node in doc.xpath("//marked-tail|//marked-text"):
        node.drop_tag()
    return html.tostring(doc, encoding="unicode", method="html")


def body_words(doc):
    for node in doc.xpath("//head|//script|//style|//noscript|//template"):
        node.drop_tree()
    return tokens(" ".join(doc.itertext()))


def parse(raw):
    return html.document_fromstring(raw.encode(), parser=html.HTMLParser(encoding="utf-8", no_network=True))


def gold(region):
    if not region or not region.strip():
        return []
    try:
        doc = parse(region)
    except ParserError:
        return []
    # Undo annotation wrappers before tokenization on both sides of the support check.
    for node in doc.xpath("//marked-tail|//marked-text"):
        node.drop_tag()
    return body_words(doc)


def metadata(item, field):
    value = (item.get("meta") or {}).get(field)
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_ -]{1,55}", value):
        return value
    return "unknown"


def candidate(matches, key, item):
    raw = item["html"]
    url = item["url"]
    region = item["main_html"]
    words = gold(region)
    actual = None
    clean = ""
    links = set()
    failures = matches.excluded[key]
    try:
        actual = old.audit.site(urlsplit(url or "").hostname)
    except (ValueError, UnicodeError):
        pass
    try:
        links, sites, doc = old.audit.ids(raw.encode(), url)
        if not actual or sites != {actual}:
            failures.add("missing or conflicting site")
        clean = scrub(doc)
        lower = clean.lower()
        if any(marker in lower for marker in MARKERS):
            failures.add("residual annotation")
        if len(words) >= 36 and not news.supported(words, body_words(parse(clean))):
            failures.add("low source support")
    except ParserError:
        failures.add("invalid source")
    if len(words) < 36:
        failures.add("short or missing region")
    matches.add(key, actual, key, raw, words)
    for link in links:
        matches.indexes["url"][link].add(key)
    if clean:
        matches.indexes["clean"][digest(clean)].add(key)
    return [
        digest(actual or ""),
        digest(raw),
        digest(clean),
        digest(region or ""),
        news.commitment(words),
        len(words),
        metadata(item, "language"),
        metadata(item, "style"),
        metadata(item, "level"),
    ]


def crosscheck(matches, path):
    matches.copies()
    for index in ("url", "clean"):
        for group in matches.indexes[index].values():
            if len(group) > 1:
                for key in group:
                    matches.excluded[key].add("internal " + index)
    for key, item in pages(path):
        matches.overlap(gold(item["main_html"]), key)
        try:
            doc = parse(item["html"])
        except ParserError:
            continue  # Already excluded on the first pass.
        for node in doc.xpath("//marked-tail|//marked-text"):
            node.drop_tag()
        matches.overlap(news.dom_tokens(doc), key)


def previous(matches, args):
    counts = Counter()

    def check(group, url, raw, label):
        counts[group] += 1
        links, sites, doc = old.audit.ids(raw, url)
        for link in links:
            for key in matches.indexes["url"].get(link, ()):
                matches.flag(key, "url")
        matches.previous(sites, raw, label, news.dom_tokens(doc))

    checked = set()
    for group, url, body, label in old.audit.legacy(args):
        if group == "earlier":
            checked.add(digest(body))
        check(group, url, body, label)
    readability = old.prepare.readability
    expected = set.union(*readability.previous_inputs().values())
    expected.update(row[1] for row in json.loads(readability.RESULTS.read_bytes())["pages"])
    require(checked == expected and len(checked) == 1333, "prior pages changed")
    for group, _, _, url, label, body, _ in old.audit.wcxb(args.wcxb):
        check(group, url, body, label)
    for key, item in old.pages(args.webmain):
        if key in matches.sites:
            matches.flag(key, "track ID")
        check("webmain", item["url"], item["html"].encode(), item["groundtruth_content"])
        matches.overlap(gold(item.get("main_html")))
    for name, _, raw, label in news.source(args.archive):
        url = "https://" + name.split("_")[1]
        check("daniel", url, raw.encode(), "")
        matches.overlap(news.reference(label))
    require(counts == PRIOR, "incomplete prior audit")


def audit(args):
    require(sys.version_info[:2] == (3, 12), "use Python 3.12")
    old.checked_versions()
    matches = news.Overlap()
    rows = {key: candidate(matches, key, item) for key, item in pages(args.full)}
    crosscheck(matches, args.full)
    previous(matches, args)
    matches.propagate()
    excluded = {k: sorted(reasons) for k, reasons in matches.excluded.items() if reasons}
    kept = {k: v for k, v in rows.items() if k not in excluded}
    require(kept, "empty cohort")
    return {
        "source": PIN,
        "revision": REV,
        "prior": PRIOR,
        "protocol": digest((HERE / "PROTOCOL.md").read_bytes()),
        "audit": digest(Path(__file__).read_bytes()),
        "columns": [
            "site_sha256",
            "raw_sha256",
            "clean_sha256",
            "region_sha256",
            "words_sha256",
            "tokens",
            "language",
            "style",
            "level",
        ],
        "retained": kept,
        "commitment": news.commitment(kept),
        "excluded": excluded,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "full",
        "webmain",
        "archive",
        "articles",
        "snippets",
        "readability",
        "dragnet",
        "wcxb",
        "output",
    ):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    data = audit(args)
    records = list(data["retained"].values())
    print(len(records), "pages on", len({row[0] for row in records}), "sites", data["commitment"])
    for index, field in enumerate(data["columns"][6:], 6):
        print(field, Counter(row[index] for row in records))
    print("Exclusions", Counter(reason for flags in data["excluded"].values() for reason in flags))
    with args.output.open("x") as f:
        json.dump(data, f, sort_keys=True, indent=2)
        f.write("\n")
