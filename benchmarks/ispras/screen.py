"""Screen the pinned ISPRAS article array offline, before running any reader."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from lxml.etree import ParserError

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from publishers import screen as publishers
from regions.screen import news, old
from webmain.run import digest, require, tokens

REV = "fc8a98ffe2454bfcb8c58e44cfce69f4132cd39c"
PIN = "2885afa56b8bcf9c88809f7c19e484d8160c96aa4c65cfa48e972b08b2bb8c6a"
SIZE = 186_622_332
COUNT = 722
PRIOR = {**publishers.PRIOR, "publishers": publishers.COUNT}


def invalid_number(_):
    raise ValueError("invalid JSON number")


def source(path):
    require(path.stat().st_size == SIZE, "wrong source size")
    raw = path.read_bytes()
    require(len(raw) == SIZE and digest(raw) == PIN, "wrong source digest")
    records = json.loads(raw.decode(), object_pairs_hook=publishers.unique, parse_constant=invalid_number)
    del raw
    require(isinstance(records, list) and len(records) == COUNT, "wrong article count")
    for index, record in enumerate(records):
        require(
            isinstance(record, dict)
            and isinstance(record.get("url"), str)
            and isinstance(record.get("html"), str)
            and isinstance(record.get("labels"), list),
            "unexpected article schema",
        )
        yield digest(f"ispras/{index}"), record


def reference(labels):
    spans = set()
    for label in labels:
        require(isinstance(label, dict), "unexpected label schema")
        categories = label.get("hypertextlabels")
        require(
            isinstance(categories, list) and all(isinstance(c, str) for c in categories),
            "unexpected category schema",
        )
        if not any(c.strip().casefold() == "text" for c in categories):
            continue
        offsets = label.get("globalOffsets")
        text = label.get("text")
        if len(categories) != 1 or not isinstance(offsets, dict) or not isinstance(text, str) or not text.strip():
            return "", "invalid body span"
        start, end = offsets.get("start"), offsets.get("end")
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            return "", "invalid body span"
        spans.add((start, end, text))
    if not spans:
        return "", "missing body"
    # Offsets order half-open intervals. They do not index the stored label text.
    ordered = sorted(spans)
    if any(left[1] > right[0] for left, right in zip(ordered, ordered[1:])):
        return "", "conflicting body spans"
    return "\n".join(span[2] for span in ordered), None


def candidate(matches, key, record):
    text, reason = reference(record["labels"])
    raw = record["html"].encode()
    row, body = publishers.inspect(matches, key, record["url"], raw, text)
    if reason:
        matches.excluded[key].discard("short reference")
        matches.excluded[key].add(reason)
    if row is None:
        # A parse failure still leaves the explicit URL available for duplicate checks.
        links, _, _ = old.audit.ids(b"<html></html>", record["url"])
        for link in links:
            matches.indexes["url"][link].add(key)
    else:
        row.append(len(raw))
    return row, (tokens(text), body)


def prior(matches, args):
    # Reuse the entire earlier screen, then include even rejected publisher candidates.
    publishers.prior(matches, args)
    count = 0
    for _, url, raw, text in publishers.source(args.publishers):
        count += 1
        try:
            links, sites, doc = old.audit.ids(raw, url)
            body = news.dom_tokens(doc)
        except ParserError:
            links, sites, _ = old.audit.ids(b"<html></html>", url)
            body = []
        for link in links:
            for key in matches.indexes["url"].get(link, ()):
                matches.flag(key, "url")
        matches.previous(sites, raw, text, body)
    require(count == PRIOR["publishers"] and sum(PRIOR.values()) == 14_308, "incomplete prior audit")


def audit(args):
    require(sys.version_info[:2] == (3, 12), "use Python 3.12")
    old.checked_versions()
    matches = news.Overlap()
    rows, bodies = {}, {}
    for key, record in source(args.source):
        rows[key], bodies[key] = candidate(matches, key, record)
    publishers.internal_matches(matches, bodies)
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
        "columns": [
            "site_sha256", "raw_sha256", "input_sha256", "text_sha256", "words_sha256", "tokens", "bytes"
        ],
        "retained": kept,
        "commitment": news.commitment(kept),
        "order": news.commitment(list(kept)),
        "excluded": excluded,
    }


def inputs(path, data):
    remaining = set(data["retained"]) | set(data["excluded"])
    order = []
    for key, record in source(path):
        require(key in remaining, "unknown article")
        remaining.remove(key)
        if key in data["retained"]:
            text, reason = reference(record["labels"])
            require(not reason, "invalid retained reference")
            raw = record["html"].encode()
            words = tokens(text)
            row = data["retained"][key]
            expected = publishers.commitment(row[0], raw, text, words) + [len(raw)]
            require(row == expected, "article content changed")
            order.append(key)
            yield key, record["html"], words
    require(not remaining and news.commitment(order) == data["order"], "article missing or out of order")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("source", "publishers", "full", "webmain", "archive", "articles", "snippets",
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
