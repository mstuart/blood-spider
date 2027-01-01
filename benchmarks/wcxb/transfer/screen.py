"""Screen WCXB test candidates against the public inventory offline. Never run a reader."""

import argparse
import json
import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from wcxb.transfer import inventory
from wcxb.transfer.inventory import HELPER_PIN, helper_hash
from wcxb.mixed_sites import screen as mixed
from legacy_news import screen as history
from webmain.run import digest, require

REV = inventory.REV


def pool(objects, rows, records):
    test = {k for split, k in objects if split == "test"}
    require(records.keys() == {k for _, k in objects}
            and all(meta["split"] == ("test" if k in test else "dev") for k, meta in records.items()),
            "index split mismatch")
    unique = test - {k for split, k in objects if split == "dev"}
    require({k for k in unique if records[k]["page_type"] not in mixed.OTHER} == rows.keys(),
            "index and tree disagree on candidate IDs")
    return {k: records[k] for k in sorted(rows)}


def pages(repo, metadata):
    for split, key, kind, url, text, raw, label in history.audit.wcxb(repo, metadata):
        require(split == "test" and key in metadata, "unexpected WCXB pair")
        require(kind and kind == metadata[key]["page_type"], "test label type mismatch")
        yield key, kind, url or "", text, raw, label


def prior(matches, rows, objects, args):
    """Keep the synchronous prior loop's counters while omitting only verified test identities."""
    original = history.audit.wcxb
    remaining = set(objects)
    require(rows.keys() == matches.sites.keys() and {("test", k) for k in rows} <= remaining,
            "incomplete candidate index")

    def checked(repo):
        for item in original(repo):
            split, key, _, _, _, raw, label = item
            require((split, key) in remaining, "duplicate or unexpected WCXB record")
            remaining.remove((split, key))
            # MixedOverlap suppresses flags only during this yield. All candidate
            # pairs, including rejected pages, were compared by mixed.candidates.
            if split == "test" and key in rows:
                require(rows[key][1:3] == [digest(raw), digest(label)], "candidate changed during audit")
                matches.internal_record = True
            try:
                yield item
            finally:
                matches.internal_record = False

    # regions.previous consumes wcxb synchronously in this single-process CLI.
    try:
        history.audit.wcxb = checked
        history.prior(matches, args)
    finally:
        history.audit.wcxb = original
        matches.internal_record = False
    require(not remaining, "incomplete WCXB inventory")
    return {**history.PRIOR, "test": history.PRIOR["test"] - len(rows)}


def audit(args):
    require(sys.version_info[:2] == (3, 12) and version("markdown-it-py") == "4.0.0"
            and version("mdurl") == "0.1.2", "check Python and Markdown dependencies")
    mixed.pub.old.checked_versions()
    require(helper_hash() == HELPER_PIN and history.audit.REV == mixed.REV == REV, "screen helpers changed")
    objects, selected = inventory.inventory(args.wcxb)
    cmd = ["git", "--no-replace-objects", "--no-lazy-fetch", "-C", args.wcxb, "cat-file", "blob",
           REV + ":metadata.json"]
    raw = subprocess.check_output(cmd)
    require(digest(raw) == mixed.preselect.INDEX, "index changed")
    metadata = pool(objects, selected, json.loads(raw, object_pairs_hook=mixed.pub.unique)["files"])
    matches, rows = mixed.candidates(metadata, pages(args.wcxb, metadata))
    counts = prior(matches, rows, objects, args)
    require(counts["test"] == 363 and sum(counts.values()) == 14_928, "wrong external inventory")
    return {
        "revision": REV,
        "split": "test",
        "index": mixed.preselect.INDEX,
        "tree_commitments": inventory.commitments(selected),
        "external": counts,
        "external_records": sum(counts.values()),
        "l3s_gn1_checked": False,
        "helpers": HELPER_PIN,
        "files": inventory.audit_files(),
        **mixed.finish(matches, rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    history.add_args(parser)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    require(not args.output.resolve().is_relative_to(HERE.parents[2]), "keep output outside the checkout")
    require(not args.output.exists(), "choose a new output path")
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    report = audit(args)
    mixed.preselect.save(args.output, report)
    print(len(report["retained"]), "pages on", report["sites"], "sites", report["commitment"])
