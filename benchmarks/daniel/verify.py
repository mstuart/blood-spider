"""Verify the selected pages using only the standard library. No extraction."""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_sites as audit
from audit_sites import HERE, digest, require

PIN = "7ad0ebc88154561969162273a1d0b693c9543d509a177985e019397aa57270c7"


def verify(report):
    require(report["revision"] == audit.REV and report["tree"] == audit.TREE, "wrong release")
    require(
        report["plan"] == audit.PLAN == digest((HERE / "SELECTION.md").read_bytes()), "wrong selection plan"
    )
    require(report["prior"] == audit.COUNTS, "incomplete comparison")
    kept, excluded = report["retained"], report["excluded"]
    require(not kept.keys() & excluded.keys(), "contradictory eligibility")
    require(len(kept) + len(excluded) == sum(audit.LANGUAGES.values()), "wrong sample")
    require(report["commitment"] == audit.commitment(kept), "changed selection")
    for key in kept.keys() | excluded.keys():
        require(re.fullmatch(r"[0-9a-f]{64}", key), "wrong page key")
    for reasons in excluded.values():
        require(reasons and sorted(set(reasons)) == reasons, "missing or duplicate reasons")
    for language, site, source, label, size in kept.values():
        require(
            language in audit.LANGUAGES and type(size) is int and size >= 36, "language or reference size"
        )
        require(all(re.fullmatch(r"[0-9a-f]{64}", x) for x in (site, source, label)), "bad digest")
    for col in (2, 3):
        require(len({v[col] for v in kept.values()}) == len(kept), "repeated input or reference")


def archive(report, path):
    remaining = set(report["retained"]) | set(report["excluded"])
    for key, language, raw, label in audit.source(path):
        page = digest(key)
        require(page in remaining, "duplicate or unknown input")
        remaining.remove(page)
        if page not in report["retained"]:
            continue
        lang, _, body, ref, size = report["retained"][page]
        require((lang, body, ref) == (language, digest(raw), digest(label)), "raw page drift")
        words = audit.reference(label)
        require(words is not None and len(words) == size, "reference changed")
    require(not remaining, "missing source file")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    raw = (HERE / "manifest.json").read_bytes()
    require(digest(raw) == PIN, "manifest changed")
    report = json.loads(raw)
    verify(report)
    if args.archive:
        archive(report, args.archive)
    audit.show(report)


if __name__ == "__main__":
    main()
