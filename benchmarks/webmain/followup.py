"""Recompute changes on both known WebMainBench cohorts without altering the first reports."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prospective as first
import refinement as earlier
from run import digest, engine, f1, plain, require, tokens

BASE = "686e69a28d70fdf28a4dc48b3c30ef6090cace4ede265a62e2145f81124eebeb"
MODES = {"md": "main_large", "text": "article_large"}


def baseline():
    reserved, ids, corpus = first.select()
    raw = (HERE / "prospective-results.json").read_bytes()
    require(digest(raw) == BASE, "first 212-page report changed")
    report = json.loads(raw)
    first.verify(report, reserved, first.freeze_bytes()[0])
    dev, rows, previous = earlier.baseline()
    raw = earlier.ARCHIVE.read_bytes()
    require(digest(raw) == earlier.PIN, "first refinement changed")
    saved = json.loads(raw)
    require(saved["scores"] == earlier.summarize(saved, dev, rows, previous), "wrong refinement scores")
    for key, record in rows.items():
        for fmt, mode in MODES.items():
            source = earlier.dev.MODES[mode][0]
            value = previous["changes"][mode].get(key, record[source])
            record["candidate_" + fmt] = saved["changes"][mode].get(key, value)
        record["trafilatura_text"] = record["text"]
    return {"initial": dev, "later": reserved}, rows | report["rows"], ids, corpus


def scores(patch, groups, prior):
    require(patch.keys() == MODES.keys(), "wrong modes")
    result = {}
    for fmt, changes in patch.items():
        require(changes.keys() <= prior.keys(), "unknown document")
        for key, row in changes.items():
            require(row != prior[key]["candidate_" + fmt], "unchanged entry")
            size, hits, four, status, sha = row
            require(all(type(x) is int and x >= 0 for x in (size, hits, four)), "invalid counts")
            # Reordering can preserve four-grams across different endpoints.
            # Each match consumes a shared start but may reuse other tokens.
            shorter = min(prior[key]["words"], size)
            require(
                hits <= shorter and four <= min(hits, max(0, shorter - 3)) and (not four or hits >= 4),
                "impossible hits",
            )
            require(status in first.STATUSES and re.fullmatch(r"[0-9a-f]{64}", sha), "invalid result")
            if status == "ok":
                require(sha != digest(""), "empty result")
            else:
                require(not size and sha == digest(""), "nonempty failure")
        for name, keys in groups.items():
            before, current, peer, longer = [], [], [], []
            empty = errors = changed = 0
            for key in sorted(keys):
                size = prior[key]["words"]
                old = prior[key]["candidate_" + fmt]
                new = changes.get(key, old)
                before.append(f1(old, size, 1))
                current.append(f1(new, size, 1))
                longer.append(f1(new, size, 4))
                peer.append(f1(prior[key]["trafilatura_" + fmt], size, 1))
                empty += int(new[3] == "empty")
                errors += int(new[3] in ("timeout", "error"))
                changed += int(key in changes)
            result[name + "_" + fmt] = {
                "pages": len(keys),
                "previous": mean(before),
                "current": mean(current),
                "trafilatura": mean(peer),
                "four": mean(longer),
                "changed": changed,
                "better": sum(a > b for a, b in zip(current, before, strict=True)),
                "worse": sum(a < b for a, b in zip(current, before, strict=True)),
                "empty": empty,
                "errors": errors,
            }
    return result


def measure(exe, corpus, groups, prior, ids, pin):
    from importlib.metadata import version

    for name, package in first.protocol()["packages"].items():
        require(version(name) == package, f"expected {name}=={package}")
    md = engine()
    fingerprint = digest(exe.read_bytes())
    name = subprocess.check_output([exe, "--version"], timeout=10, text=True).strip()
    pages = first.load_pages(corpus.read_bytes(), groups["initial"] | groups["later"], ids, pin)
    changes = {fmt: {} for fmt in MODES}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for key in sorted(prior):
            source, label = pages[key]
            path.write_bytes(source.encode())
            gold = tokens(plain(label, md))
            require(len(gold) == prior[key]["words"], "reference drift")
            for fmt in MODES:
                reader = "candidate_" + fmt
                row = first.observe(reader, {"candidate": exe}, path, source, gold, md)
                if row != prior[key][reader]:
                    changes[fmt][key] = row
    require(digest(exe.read_bytes()) == fingerprint, "executable changed")
    return {"version": name, "sha256": fingerprint, "changes": changes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--measure", type=Path)
    mode.add_argument("--verify", type=Path)
    mode.add_argument("--replay", type=Path)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--corpus", type=Path)
    args = parser.parse_args()
    if args.verify and (args.spider or args.corpus):
        parser.error("verification is offline")
    if not args.verify and not (args.spider and args.corpus):
        parser.error("supply --spider and --corpus")
    groups, prior, ids, pin = baseline()
    if not args.measure:
        saved = json.loads((args.verify or args.replay).read_bytes())
        require(saved["base"] == [BASE, earlier.PIN], "different baselines")
        require(re.fullmatch(r"spider \d+\.\d+\.\d+", saved["version"]), "invalid version")
        require(re.fullmatch(r"[0-9a-f]{64}", saved["sha256"]), "invalid binary digest")
        require(scores(saved["changes"], groups, prior) == saved["scores"], "different results")
        if args.verify:
            print(json.dumps(saved["scores"], indent=2))
            return
    data = measure(args.spider.resolve(strict=True), args.corpus, groups, prior, ids, pin)
    if args.replay:
        require(saved["changes"] == data["changes"], "different reader results")
        print("Matched Markdown and article text across all 388 known pages")
        return
    data["base"] = [BASE, earlier.PIN]
    data["scores"] = scores(data["changes"], groups, prior)
    first.save(args.measure, data)
    print(json.dumps(data["scores"], indent=2))


if __name__ == "__main__":
    main()
