"""Compare article extraction on the two previously scored WCXB splits."""

import argparse
import json
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
PIN = "c580dadafd4f877d11e6141935cde1cbf210ee501f371f0dbafbdd1338e11370"
PIN65 = "7e8417c95f0c4407b44bfe192bfdb09a78cec1ab12fe2e2aaeb0ed8ff804e045"
PIN66 = "a70e851867c9843417999ec759299497e2fa0df531684165b36ec7157eae78e4"
PIN67 = "784a0f07111e1dfc01b45d1610af651632b14d40fc208b93b65a8c00622870a3"
PIN69 = "b926bee89ac11f7d8d412861ac5875a8ffd53302793a146ef2feedfcf7616aab"
PIN70 = "ea99f8bbe283ce110d5b8aa0dd890ebf4025561649a13cb05058b91727cd476a"
GRID_PIN = "d5017975a8d638632523b8fd3604fabc093af8bc0c0ace34a56706ce93e736ea"
CURRENT_PIN = "46e0dfeb444dc193ccd68b531a968f22e836341e8201859c8ba7605316a0d907"
SUPPLEMENTS_PIN = "613a7a2b887b308c6d8c1f0cd95d66b29f6484ba70cc85020a23e5e91302db06"
MENU_PIN = "c2d409915e0a17c3207b4ed52a9839ca53fb98fc73644d7e1836bcf9178ee31e"
BOUNDARY_PIN = "e5a39e0ab0351df36e7f08f8cb64d53fc9bf9c455993f983225826d1b90e1529"


def baseline():
    # Use the original verifiers to reconstruct their last approved rows.
    with redirect_stdout(StringIO()):
        test = cards.expected()
        dev_rows = reserved.manifest()
        dev = slots.expected(dev_rows)["readers"]["candidate"]["rows"]
    return {
        "dev": (dict(zip(dev_rows, dev, strict=True)), [v[-2:] for v in dev_rows.values()], slots.PIN),
        "test": (test, wcxb.archived()["snippet_totals"], cards.PIN),
    }


def compare(binary, repo, prior):
    info = wcxb.articles.binary_info(binary)
    report = {"reader": info, "splits": {}}
    with TemporaryDirectory() as work:
        page = Path(work) / "page.html"
        for split, (before, labels, pin) in prior.items():
            if split == "dev":
                documents = reserved.selected(repo, reserved.manifest())
            else:
                documents = ((key, item, raw) for key, _, item, raw in wcxb.inputs(repo))
            changes = {}
            rows = []
            for (key, item, raw), expected in zip(documents, before, strict=True):
                wcxb.require(key == expected, "input order")
                page.write_bytes(raw)
                row = wcxb.count(item, *wcxb.articles.extract(binary, page))
                rows.append(row)
                if row != before[key]:
                    changes[key] = row
            report["splits"][split] = dict(previous=pin, changes=changes, scores=wcxb.summary(rows, labels))
    wcxb.require(wcxb.articles.binary_info(binary) == info, "executable changed")
    return report


def verify(report, prior):
    wcxb.require(report["splits"].keys() == prior.keys(), "wrong split")
    for split, (before, labels, pin) in prior.items():
        record = report["splits"][split]
        wcxb.require(record["previous"] == pin, "wrong prior report")
        after = before.copy()
        print(split, "previous", wcxb.summary(list(before.values()), labels))
        for key, row in record["changes"].items():
            old = before[key]
            wcxb.require(old[0] + old[2] == row[0] + row[2] and old[3] + old[5] == row[3] + row[5],
                         "reference length changed")
            wcxb.require(old[-1] != row[-1], "unchanged output hash")
            after[key] = row
            print(split, key, "F1", wcxb.word_scores(old)[2], "to", wcxb.word_scores(row)[2],
                  "word counts", old[:3], "to", row[:3])
        scores = wcxb.summary(list(after.values()), labels)
        wcxb.require(scores == record["scores"], "score drift")
        print(split, "new", scores)
        print(split, len(record["changes"]), "changed pages of", len(before))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--measure", type=Path)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--verify", action="store_true")
    archive = parser.add_mutually_exclusive_group()
    archive.add_argument("--historical", action="store_true", help="replay the original figure baseline through 0.64")
    archive.add_argument("--snapshot", choices=("0.65", "0.66", "0.67", "0.69", "0.70", "boundaries", "menus", "grids", "supplements"), help="replay an earlier baseline (default: current reader)")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--wcxb", type=Path)
    parser.add_argument("--benchmarks", type=Path, default=HERE.parent)
    args = parser.parse_args()
    if (args.historical or args.snapshot) and not args.replay:
        parser.error("use --historical or --snapshot with --replay")
    if not args.verify and not args.wcxb:
        parser.error("provide --wcxb for a live run")
    if bool(args.measure) != bool(args.output) or (args.output and args.output.exists()):
        parser.error("use --measure with a new --output file")
    sys.path.insert(0, str(args.benchmarks.resolve()))
    from cards import run as cards
    from reserved import run as reserved
    from slots import run as slots

    wcxb = cards.depth.wcxb
    slots.wcxb = reserved.wcxb = wcxb
    slots.reserved = reserved
    prior = baseline()
    if args.measure:
        report = compare(args.measure.resolve(strict=True), args.wcxb, prior)
        with args.output.open("x") as output:
            json.dump(report, output, indent=2)
            output.write("\n")
    else:
        raw = (HERE / "results.json").read_bytes()
        wcxb.require(wcxb.digest(raw) == PIN, "archived results changed")
        report = json.loads(raw)
        if not args.historical:
            for number, pin in (("65", PIN65), ("66", PIN66), ("67", PIN67), ("69", PIN69), ("70", PIN70)):
                verify(report, prior)
                current = (HERE / f"results{number}.json").read_bytes()
                wcxb.require(wcxb.digest(current) == pin, f"0.{number} results changed")
                report = json.loads(current)
                if args.snapshot == f"0.{number}":
                    break
            else:
                verify(report, prior)
                for name, pin in (("boundaries", BOUNDARY_PIN), ("menus", MENU_PIN),
                                  ("grids", GRID_PIN), ("supplements", SUPPLEMENTS_PIN), ("layouts", CURRENT_PIN)):
                    current = (HERE / f"results-{name}.json").read_bytes()
                    wcxb.require(wcxb.digest(current) == pin, f"changed {name} snapshot")
                    report = json.loads(current)
                    if args.snapshot == name or name == "layouts":
                        break
                    verify(report, prior)
    verify(report, prior)
    if args.replay:
        live = compare(args.replay.resolve(strict=True), args.wcxb, prior)
        wcxb.require(live["splits"] == report["splits"], "page outputs, statuses or scores changed")
        print(live["reader"], "480 pages matched")
