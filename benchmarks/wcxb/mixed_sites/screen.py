"""Audit WCXB mixed development sites offline. Never invoke a reader."""

import argparse
import gzip
import json
import subprocess
import sys
from urllib.parse import urlsplit
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from reserved import preselect
from technical import overlap
from webmain.run import digest, require, tokens

pub = overlap.ispras.publishers
news = pub.news
REV = preselect.REV
COUNT = 458
WIRE = 4 * 1024 * 1024
OTHER = {"article", "listing", "collection"}
TECHNICAL = {"phcode.dev", "suryaavala.com", "agstack.org"}
COLUMNS = ["site_sha256", "raw_sha256", "label_sha256", "text_sha256",
           "words_sha256", "tokens", "page_type", "bytes"]


def eligible(records):
    # In the pinned index every stem shared between splits belongs to test.
    return {key: meta for key, meta in sorted(records.items())
            if meta["split"] == "dev" and meta["page_type"] not in OTHER}


def pool(repo):
    # Also check the tree, all 139 ambiguous stems and the historical article pool.
    earlier = json.loads((HERE.parents[1] / "reserved/preselection.json").read_bytes())
    require(preselect.preselect(repo) == earlier and pub.old.audit.REV == REV, "changed split")
    raw = subprocess.check_output(["git", "--no-replace-objects", "-C", repo,
                                   "cat-file", "blob", REV + ":metadata.json"])
    require(digest(raw) == preselect.INDEX, "index changed")
    records = json.loads(raw, object_pairs_hook=pub.unique)["files"]
    selected = eligible(records)
    require(len(selected) == COUNT and all(k.isdecimal() for k in selected), "candidate count or ID")
    return selected


def records(repo, keys):
    """Read just the requested development pairs, in ascending ID order."""
    git = ["git", "--no-replace-objects", "-C", repo, "cat-file", "--batch"]
    with subprocess.Popen(git, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        def blob(name):
            proc.stdin.write(f"{REV}:dev/{name}\n".encode())
            proc.stdin.flush()
            _, kind, size = proc.stdout.readline().split()
            require(kind == b"blob", "missing input")
            data = proc.stdout.read(int(size))
            require(len(data) == int(size) and proc.stdout.read(1) == b"\n", "truncated input")
            return data

        for key in sorted(keys):
            require(key.isascii() and key.isdecimal(), "invalid stem")
            label = blob(f"ground-truth/{key}.json")
            raw = gzip.decompress(blob(f"html/{key}.html.gz"))
            data = json.loads(label)
            kind = (data.get("_internal") or {}).get("page_type")
            if isinstance(kind, dict):
                kind = kind.get("primary")
            text = (data.get("ground_truth") or {}).get("main_content") or ""
            yield key, kind, data.get("url") or "", text, raw, label
        proc.stdin.close()
        require(proc.wait() == 0, "WCXB read failed")


def row(site, kind, text, raw, label, words):
    return [site, digest(raw), digest(label), digest(text), news.commitment(words),
            len(words), kind, len(raw)]


class MixedOverlap(news.Overlap):
    internal_record = False

    def flag(self, key, reason, other=None):
        # Candidate pairs were already compared by internal_matches(), which
        # excludes duplicates on both sides without rejecting unrelated siblings.
        if not self.internal_record:
            super().flag(key, reason, other)


def prior(matches, args):
    # The frozen inventory traverses all WCXB records, including candidates.
    # Mark the current record only while the synchronous consumer processes it.
    # No other input can be exempted even if its bytes or stem are identical.
    original = pub.old.audit.wcxb
    seen = set()

    def inventory(repo):
        for item in original(repo):
            split, key = item[:2]
            matches.internal_record = split == "dev" and key in matches.sites
            if matches.internal_record:
                require(key not in seen, "duplicate candidate in inventory")
                seen.add(key)
            try:
                yield item
            finally:
                matches.internal_record = False

    try:
        pub.old.audit.wcxb = inventory
        counts = overlap.prior(matches, args)
    finally:
        pub.old.audit.wcxb = original
        matches.internal_record = False
    require(seen == set(matches.sites), "incomplete candidate inventory")
    return counts


def candidates(metadata, pages):
    matches = MixedOverlap()
    rows, bodies = {}, {}
    for key, kind, url, text, raw, label in pages:
        require(key in metadata and key not in rows, "unexpected candidate ID")
        meta = metadata[key]
        info, body = pub.inspect(matches, key, url, raw, text)
        if info is None:
            links, _, _ = pub.old.audit.ids(b"<html></html>", url)
            for link in links:
                matches.indexes["url"][link].add(key)
        if "invalid source" not in matches.excluded[key]:
            wire = json.dumps(raw.decode(), ensure_ascii=False).encode()
            if len(wire) > WIRE:
                matches.excluded[key].add("oversized batch input")
        site = digest(matches.sites[key] or "")
        if site != preselect.site(meta):
            matches.excluded[key].add("index site mismatch")
        if kind != meta["page_type"] or not kind:
            matches.excluded[key].add("index type mismatch")
        words = tokens(text)
        rows[key] = row(site, meta["page_type"], text, raw, label, words)
        bodies[key] = (words, body)
    require(rows.keys() == metadata.keys(), "missing candidate")
    pub.internal_matches(matches, bodies)
    return matches, rows


def finish(matches, rows):
    for site in TECHNICAL:
        for key in matches.indexes["site"].get(site, ()):
            matches.flag(key, "technical study site")
    matches.propagate()
    excluded = {k: sorted(v) for k, v in matches.excluded.items() if v}
    kept = {k: v for k, v in rows.items() if k not in excluded}
    require(set(kept) | set(excluded) == set(rows), "unknown exclusion")
    return {
        "columns": COLUMNS,
        "candidates": len(rows),
        "candidate_types": Counter(v[6] for v in rows.values()),
        "retained_types": Counter(v[6] for v in kept.values()),
        "sites": len({v[0] for v in kept.values()}),
        "retained": kept,
        "commitment": news.commitment(kept),
        "excluded": excluded,
        "reasons": Counter(reason for flags in excluded.values() for reason in flags),
    }


def audit(args):
    require(sys.version_info[:2] == (3, 12), "use Python 3.12")
    pub.old.checked_versions()
    metadata = pool(args.wcxb)
    matches, rows = candidates(metadata, records(args.wcxb, metadata))
    inventory = prior(matches, args)
    return {
        "revision": REV,
        "index": preselect.INDEX,
        "inventory": inventory,
        "external_records": sum(inventory.values()) - len(rows),
        "protocol": digest((HERE / "PROTOCOL.md").read_bytes()),
        "audit": digest(Path(__file__).read_bytes()),
        "prior_screen": digest(Path(pub.regions.__file__).read_bytes()),
        **finish(matches, rows),
    }


def inputs(repo, data):
    kept = data["retained"]
    require(data["columns"] == COLUMNS and data["revision"] == REV
            and news.commitment(kept) == data["commitment"], "manifest changed")
    for key, kind, url, text, raw, label in records(repo, kept):
        words = tokens(text)
        site = digest(pub.old.audit.site(urlsplit(url).hostname) or "")
        require(kept[key] == row(site, kind, text, raw, label, words), "input changed")
        yield key, raw.decode(), words


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("articles", "snippets", "readability", "dragnet", "wcxb", "webmain",
                   "archive", "full", "publishers", "ispras", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    require(not args.output.exists(), "choose a new output path")
    report = audit(args)
    print(len(report["retained"]), "pages on", report["sites"], "sites", report["commitment"])
    print("Exclusions", report["reasons"])
    preselect.save(args.output, report)
