"""Check the membership and integrity of the WCXB subset without scoring it."""

import argparse
import json
import re
import sys
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from source import REV, require, wcxb

MANIFEST = Path(__file__).with_name("manifest.json")
PIN = "dd137847bf69ef371faebb130f45a6c1f9103859120596ece5c3cf3cf6c29fe1"


def digest(data):
    return sha256(data).hexdigest()


def manifest():
    raw = MANIFEST.read_bytes()
    require(digest(raw) == PIN, "manifest changed")
    manifest = json.loads(raw)
    require(manifest["wcxb"] == REV, "revision mismatch")
    rows = manifest["rows"]
    require(len(rows) == 150 and len({r[0] for r in rows.values()}) == 143, "unexpected sample")
    require(
        len(manifest["excluded_ids"]) == 107 and not rows.keys() & manifest["excluded_ids"].keys(),
        "invalid exclusions",
    )
    return rows


def records(repo):
    rows = manifest()
    found = set()
    for split, key, kind, _, text, html, label in wcxb(repo, rows):
        if split != "test" or key not in rows:
            continue
        domain, *expected = rows[key]
        require(kind == "article" and key not in found, "unexpected type or duplicate")
        actual = [digest(html), digest(label), digest(text.encode()), len(re.findall(r"\w+", text.lower()))]
        require(expected == actual, "fixture drift")
        found.add(key)
        yield key, domain, json.loads(label)["ground_truth"], html
    require(found == set(rows), "missing IDs")


def selected(repo):
    for key, domain, item, html in records(repo):
        yield key, domain, item["main_content"], html


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("repo", type=Path)
    args = ap.parse_args()
    sites = [site for _, site, _, _ in selected(args.repo)]
    print(f"Verified {len(sites)} WCXB articles on {len(set(sites))} domains")
