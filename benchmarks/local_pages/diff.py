"""Show Spider score changes between two matched local_pages reports."""

import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare import PINS, unique
from score import summarize

SETTINGS = ("spider_sha256", "resolve_streams")
LABELS = ("id", "site", "kind")
HASHES = ("html_sha256", "reference_sha256")
READERS = ("spider", "trafilatura")


def fields(value, names):
    if not isinstance(value, dict) or value.keys() != set(names):
        raise ValueError("invalid report fields")


def check_text(value, pattern, name):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError(f"invalid {name}")


def validate_result(result, kind):
    fields(result, ("status", "word", "four"))
    if result["status"] not in ("ok", "empty", "error"):
        raise ValueError("invalid reader status")
    for metric in ("word", "four"):
        value = result[metric]
        if type(value) not in (int, float) or not 0 <= value <= 1:
            raise ValueError("invalid reader score")
        if result["status"] != "ok" and value:
            raise ValueError("failed or empty answers must score zero")
    # Mixed scores use the same tokens. One matching four-gram guarantees
    # word overlap, even when repeated words raise four-token F1 above word F1.
    if kind == "mixed" and result["four"] and not result["word"]:
        raise ValueError("mixed four-token match requires word overlap")


def load(path):
    try:
        report = json.loads(path.read_text("utf-8"), object_pairs_hook=unique)
    except (ValueError, OSError, RecursionError):
        raise ValueError("could not read report as UTF-8 JSON with unique keys") from None

    fields(report, (*SETTINGS, "python", "packages", "summary", "rows"))
    fields(report["packages"], PINS)
    for version in (report["python"], *report["packages"].values()):
        check_text(version, r"[0-9]+\.[0-9]+\.[0-9]+(?:(?:a|b|rc)[0-9]+)?", "version")
    check_text(report["spider_sha256"], r"[0-9a-f]{64}", "executable hash")
    if not isinstance(report["resolve_streams"], bool):
        raise ValueError("invalid resolve_streams setting")
    if not isinstance(report["rows"], list) or not report["rows"]:
        raise ValueError("expected a nonempty list of pages")

    pages, inputs = {}, set()
    for row in report["rows"]:
        fields(row, (*LABELS, *HASHES, *READERS))
        for key in ("id", "site"):
            check_text(row[key], r"[a-zA-Z0-9_.-]{1,96}", key)
        for key in HASHES:
            check_text(row[key], r"[0-9a-f]{64}", key)
        for reader in READERS:
            validate_result(row[reader], row["kind"])
        if row["id"] in pages or row["html_sha256"] in inputs:
            raise ValueError("duplicate page ID or HTML")
        pages[row["id"]] = row
        inputs.add(row["html_sha256"])

    summary = summarize(report["rows"])
    # Compare JSON types too, so true cannot stand in for a count of 1.
    if json.dumps(report["summary"], sort_keys=True) != json.dumps(summary, sort_keys=True):
        raise ValueError("summary does not match rows")
    return dict(report, rows=pages, summary=summary)


def settings(report):
    return {key: report[key] for key in SETTINGS}


def diff(before, after):
    left, right = before["rows"], after["rows"]
    if any(before[k] != after[k] for k in ("python", "packages")):
        raise ValueError("Python or package versions changed")
    if left.keys() != right.keys():
        raise ValueError("page IDs changed")

    changed, pairs = [], []
    for key, page in left.items():
        other = right[key]
        if any(page[k] != other[k] for k in (*LABELS, *HASHES, "trafilatura")):
            raise ValueError("page labels, inputs, references or Trafilatura results changed")
        # Use the original pairing rules with the earlier Spider run as the peer.
        pairs.append(dict(other, trafilatura=page["spider"]))
        if page["spider"] != other["spider"]:
            labels = {k: page[k] for k in LABELS}
            changed.append(dict(labels, before=page["spider"], after=other["spider"]))

    summary = {}
    for kind, group in summarize(pairs).items():
        start, end = before["summary"][kind]["spider"], after["summary"][kind]["spider"]
        paired = {metric: dict(improvements=p["wins"], regressions=p["losses"], ties=p["ties"])
                  for metric, p in group["paired"].items()}
        summary[kind] = dict(pages=group["pages"], sites=group["sites"], before=start, after=end,
                             delta={k: end[k] - start[k] for k in start}, paired=paired,
                             trafilatura=before["summary"][kind]["trafilatura"])
    return dict(before=settings(before), after=settings(after), summary=summary, changed=changed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args(argv)
    try:
        result = diff(load(args.before), load(args.after))
    except RecursionError:
        parser.error("invalid report nesting")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, allow_nan=False, indent=2))
    return int(any(group[key]["errors"] for group in result["summary"].values()
                   for key in ("before", "after", "trafilatura")))


if __name__ == "__main__":
    sys.exit(main())
