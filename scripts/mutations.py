#!/usr/bin/env python3
"""Measure exported price decisions on fixed offline mutations at --recover-at 75."""

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class Case:
    name: str
    original: str
    changed: str
    # None means that the page doesn't identify a unique, valid price.
    price: int | None
    css: str = ".price"
    witness: str = ""
    review: bool = False


TEST_ID = "<b class=price data-testid=due>29</b>"
PROP = "<b class=price itemprop=price>29</b>"
PANEL = "<section id=total><b class=price>29</b></section>"
PLAIN = "<b class=price>29</b>"
REPEATED = "<b class=price itemprop=price>29</b><s itemprop=price>69</s>"

CASES = [
    Case("price update", PLAIN, "<b class=price>31</b>", 31),
    Case("class order", "<b class='price red'>29</b>", "<b class='red price wide'>31</b>", 31),
    Case("existing itemprop", PROP, "<strong itemprop=price>31</strong>", 31),
    Case("existing witness", PROP, "<em itemprop=price>31</em>", 31, witness="[itemprop=price]"),
    Case("test ID and decoy", TEST_ID, "<b>29</b><div><i data-testid=due>31</i></div>", 31),
    Case("QA attribute", "<b class=price data-qa=due>29</b>",
         "<s>29</s><strong class=new data-qa=due>31</strong>", 31),
    Case("accessible reference", "<b class=price aria-labelledby=total>29</b>",
         "<b aria-labelledby=original>29</b><b aria-labelledby=total>31</b>", 31),
    Case("nested panel", PANEL,
         "<section id=list><b>29</b></section><section id=total><div><b>31</b></div></section>", 31),
    Case("panel order", "<div data-field=due><b class=price>29</b></div>",
         "<div data-field=due><b>31</b></div><div data-field=tax><b>7</b></div>", 31),
    Case("witness plus marker", TEST_ID, "<strong data-testid=due>31</strong>", 31,
         witness="[data-testid=due]"),
    # Recoverable by human inspection, but these pages have weak or contradictory evidence.
    Case("only style survives", "<div class=total><b class=price>29</b></div>",
         "<div class=summary><b class=price>31</b></div>", 31, ".total .price", review=True),
    Case("primary reused", TEST_ID, "<b class=price data-testid=list>29</b><i data-testid=due>31</i>",
         31, review=True),
    Case("lost witness", "<b class='price proof' itemprop=price>29</b>",
         "<b itemprop=price>31</b>", 31, witness=".proof", review=True),
    Case("sole wrong test ID", TEST_ID, "<b class=price data-testid=tax>7</b>", None),
    Case("sole wrong panel", PANEL, "<section id=shipping><b class=price>7</b></section>", None),
    Case("partial class overlap", "<b class='price current'>29</b>", "<b class='price previous'>69</b>", None),
    Case("style decoy", "<div class=total><b class=price>29</b></div>",
         "<div class=shipping><b class=price>7</b></div>", None, ".total .price"),
    Case("duplicate after move", PROP, "<b itemprop=price>69</b><div><i itemprop=price>31</i></div>", None),
    Case("duplicate on direct hit", PROP, "<b class=price itemprop=price>69</b><i itemprop=price>31</i>", None),
    Case("duplicate in original", REPEATED, "<s itemprop=price>69</s>", None),
    Case("witness conflict", PROP, "<s class=price>69</s><b itemprop=price>31</b>", None, witness="[itemprop=price]"),
    Case("invalid number", TEST_ID, "<i data-testid=due>31 EUR</i>", None),
    Case("identical alternatives", PROP, "<b itemprop=price>31</b><b itemprop=price>69</b>", None),
    Case("deleted", TEST_ID, "<p>Out of stock</p>", None),
]


def run(binary, directory, *args):
    result = subprocess.run([binary, *args], cwd=directory, capture_output=True, timeout=15)
    if result.returncode not in (0, 1) or result.stderr:
        raise RuntimeError((args, result.returncode, result.stderr[:500]))
    return result.returncode, json.loads(result.stdout)


def measure(reader, writer, label, verbose):
    counts = Counter()
    failures = []
    with TemporaryDirectory() as folder:
        root = Path(folder)
        for case in CASES:
            spec = {"name": "price", "css": case.css, "type": "number"}
            if case.witness:
                spec["witness"] = case.witness
            schema = {"rows": "article", "fields": [spec]}
            (root / "schema.json").write_text(json.dumps(schema), encoding="utf-8")
            for name, source in (("original", case.original), ("changed", case.changed)):
                (root / f"{name}.html").write_text(f"<article>{source}</article>", encoding="utf-8")
            code, snapshot = run(writer, root, "record", "original.html", "--schema", "schema.json")
            if code or snapshot["expected"][0]["fields"][0]["value"] != "29":
                raise RuntimeError(f"bad fixture for {case.name}")
            (root / "snap.json").write_text(json.dumps(snapshot), encoding="utf-8")
            code, replay = run(reader, root, "test", "snap.json")
            if code or replay != {"ok": True, "changes": []}:
                raise RuntimeError(f"unexpected replay change for {case.name}: {replay}")
            code, rows = run(reader, root, "extract", "changed.html", "--baseline", "snap.json", "--recover-at", "75")
            row, = rows
            value = row["data"]["price"]
            status = row["checks"][0]["status"]
            if code != int(value is None) or row["ok"] != (value is not None):
                raise RuntimeError(f"inconsistent export for {case.name}")
            if value is None:
                result = "abstained"
                if case.price is not None:
                    counts["withheld valid"] += 1
                    if not case.review:
                        failures.append(case.name)
            elif value == case.price:
                result = "correct"
                if case.review:
                    failures.append(case.name)
            else:
                result = "false positive"
                failures.append(case.name)
            counts[result] += 1
            if verbose:
                print(f"{label:12} {case.name:27} {result:16} {status:10} {value}")
    print(f"{label}: {len(CASES)} pages, {counts['correct']} correct, "
          f"{counts['abstained']} abstained ({counts['withheld valid']} valid), "
          f"{counts['false positive']} false positives")
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spider", type=Path)
    parser.add_argument("--before", type=Path, help="also run an older Spider binary and check its snapshots")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    binary = args.spider.resolve()
    failures = []
    if args.before:
        before = args.before.resolve()
        measure(before, before, "before", args.verbose)
        failures.extend(measure(binary, before, "old snapshot", args.verbose))
    failures.extend(measure(binary, binary, "current", args.verbose))
    if failures:
        raise SystemExit(f"Unexpected decisions: {', '.join(failures)}")


if __name__ == "__main__":
    main()
