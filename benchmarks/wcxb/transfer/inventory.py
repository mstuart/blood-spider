"""Verify WCXB test candidate identities using Git tree entries and two Spider manifests."""

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from wcxb.membership import MANIFEST, PIN, REV, digest, require

COLLECTIONS = "3aa1d755c36bbaf0b50dc6cf12bed131d1b04cea8892e5424798c1d8c808cc76"
PINS = {
    "ids": "d5b45d2300025e672f49e435f32ba07687807a2bd067d1a97f16a57d2f36f3f0",
    "html": "f0ec8a520228e54fcb15f5177a37948a9dc86afcd6de5fcf3e3207512a78e6f7",
    "pairs": "c12880bbd2466ef0d06c035d68e5697ade7cbfc29738d798acce013be723705b",
}


HELPERS = (
    "articles/requirements.txt", "articles/run.py", "snippets/run.py", "readability/run.py",
    "quality/run.py", "unseen/prepare.py", "reserved/preselect.py", "wcxb/source.py",
    "wcxb/membership.py", "wcxb/audit.py", "wcxb/mixed_sites/screen.py", "webmain/run.py",
    "webmain/select_pages.py", "daniel/audit_sites.py", "regions/screen.py", "publishers/screen.py",
    "ispras/screen.py", "ispras/compare.py", "technical/overlap.py", "technical/screen.py",
    "technical/compare.py", "technical/reference.py", "legacy_news/screen.py",
)
HELPER_PIN = "7164b140f51e05a1f33e437a6220076818aa6ae83713d0f9b80acf0859ad08ed"


def helper_hash():
    files = {name: digest((HERE.parents[1] / name).read_bytes()) for name in HELPERS}
    return digest(json.dumps(files, sort_keys=True, separators=(",", ":")).encode())


def audit_files():
    return {name: digest((HERE / name).read_bytes()) for name in ("inventory.py", "screen.py", "PROTOCOL.md")}


def manifest(path, pin):
    raw = path.read_bytes()
    require(digest(raw) == pin, "changed manifest " + path.name)
    data = json.loads(raw)
    require(data["wcxb"] == REV, "wrong revision")
    return data


def groups():
    article = manifest(MANIFEST, PIN)
    collection = manifest(HERE.parents[1] / "collections/manifest.json", COLLECTIONS)["development"]
    require(collection["split"] == "test", "wrong collection split")
    return (article["rows"].keys() | article["excluded_ids"].keys(),
            collection["rows"].keys() | collection["excluded"].keys())


def tree(lines):
    """Keep leading zeros and both occurrences of stems shared across splits."""
    html, labels = {}, {}
    for line in lines:
        entry, path = line.split("\t", 1)
        if not path.startswith(("dev/html/", "dev/ground-truth/", "test/html/", "test/ground-truth/")):
            continue
        match = re.fullmatch(r"(dev|test)/(html|ground-truth)/([0-9]+)\.(html\.gz|json)", path)
        require(match, "unexpected WCXB path")
        split, field, key, ext = match.groups()
        mode, kind, oid = entry.split()
        require(mode in ("100644", "100755") and kind == "blob" and re.fullmatch("[a-f0-9]{40}", oid),
                "unexpected WCXB object")
        table = html if field == "html" else labels
        require(ext == ("html.gz" if field == "html" else "json") and (split, key) not in table,
                "wrong extension or duplicate entry")
        table[split, key] = oid
    require(html.keys() == labels.keys(), "unpaired entries")
    return {pair: [oid, labels[pair]] for pair, oid in html.items()}


def commitments(rows):
    values = {"ids": sorted(rows), "html": {k: v[0] for k, v in rows.items()}, "pairs": rows}
    return {name: digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())
            for name, value in values.items()}


def select(objects, articles, collections):
    dev, test = ({k for s, k in objects if s == split} for split in ("dev", "test"))
    shared = dev & test
    require((len(dev), len(test), len(shared)) == (1497, 511, 139), "wrong split inventory")
    require(all(objects["dev", k][0] == objects["test", k][0] for k in shared), "shared HTML differs")
    freq = Counter(v[0] for v in objects.values())
    require(Counter(freq.values()) == {1: 1730, 2: 139}, "unexpected HTML reuse")
    require((len(articles), len(collections)) == (257, 74)
            and articles.isdisjoint(collections) and articles | collections <= test, "test groups changed")
    other = test - articles - collections
    require(tuple(len(group & shared) for group in (articles, collections, other)) == (79, 28, 32),
            "shared groups changed")
    rows = {key: objects["test", key] for key in sorted(other - shared)}
    require(len(rows) == 148 and commitments(rows) == PINS, "candidate identities changed")
    return rows


def inventory(repo):
    cmd = ["git", "--no-replace-objects", "--no-lazy-fetch", "-C", repo, "ls-tree", "-r", REV]
    objects = tree(subprocess.check_output(cmd, text=True).splitlines())
    articles, collections = groups()
    return objects, select(objects, articles, collections)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wcxb", type=Path, required=True)
    _, rows = inventory(parser.parse_args().wcxb)
    print(json.dumps(dict(revision=REV, candidates=len(rows), commitments=commitments(rows)), sort_keys=True))
