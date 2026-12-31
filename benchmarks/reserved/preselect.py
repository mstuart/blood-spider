"""Select a WCXB development pool using only the index and repository tree."""
import argparse
import json
import re
import subprocess
from hashlib import sha256
from pathlib import Path

from courlan import extract_domain

REV = "c039d5ee9f5a3a984a0e167e63aacd04e76e78a9"
INDEX = "f01ae8e0cf7d7a97f8a05e2a6c6416c56fcd758e5686bf932f1e59f3b3acdba5"


def digest(value):
    return sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def require(test, reason):
    if not test:
        raise ValueError(reason)


def save(output, report):
    with output.open("x", encoding="utf-8") as f:
        json.dump(report, f, sort_keys=True, indent=2)
        f.write("\n")
    print(digest(output.read_bytes()), output)


def site(record):
    name = extract_domain("https://" + record["domain"])
    return digest(name) if name else ""


def preselect(repo):
    git = ["git", "--no-replace-objects", "-C", str(repo)]
    paths = subprocess.check_output([*git, "ls-tree", "-r", "--name-only", REV]).decode().splitlines()
    pairs = {}
    for path in paths:
        found = re.fullmatch(r"(dev|test)/(ground-truth|html)/(\d+)\.(json|html\.gz)", path)
        if found:
            split, field, key, _ = found.groups()
            pairs.setdefault((split, key), set()).add(field)
    require(all(len(pair) == 2 for pair in pairs.values()), "unpaired data")
    dev, test = ({key for s,key in pairs if s == split} for split in ("dev","test"))
    require((len(dev), len(test), len(dev & test)) == (1497, 511, 139), "unexpected upstream split")
    index = subprocess.check_output([*git, "show", REV + ":metadata.json"])
    require(digest(index) == INDEX, "index changed")
    records = json.loads(index)["files"]
    require(set(records) == dev | test, "incomplete index")
    require({key for key, item in records.items() if item["split"] == "test"} == test, "test split drift")
    held = {site(records[k]) for k in test}
    pool = {k:site(records[k]) for k in sorted(dev-test) if records[k]["page_type"] == "article"}
    rows = {k:d for k,d in pool.items() if d and d not in held}
    return dict(revision=REV, index=INDEX, excluded_shared_ids=len(dev & test),
                unambiguous_articles=len(pool), outside_test=len(rows),
                domains=len(set(rows.values())), rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wcxb", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = preselect(args.wcxb)
    print({k:v for k,v in report.items() if k != "rows"})
    save(args.output, report)
