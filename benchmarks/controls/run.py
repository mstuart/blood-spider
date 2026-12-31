"""Replay the four saved-file options against the frozen 0.18 WCXB defaults."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import platform
import re
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
# Load by path so neither this script nor Python's collections shadows the scorer.
spec = spec_from_file_location("collection_protocol", HERE.parent / "collections" / "run.py")
protocol = module_from_spec(spec)
spec.loader.exec_module(protocol)
wcxb, digest, require = protocol.wcxb, protocol.digest, protocol.require
FROZEN = "93a4c1025f2f27b481314aead7167c7cb8cbeaf9c0b4bd001e45e39b369147f0"
BASE = "0a560aae87d89e6ae26d0aea0ca4f4d5d2636b10ca67bd8ab2661851b03fe4b1"
OPTIONS = {
    "filtered": ["collection", "--filter-controls"],
    "large": ["collection", "--large-file"],
    "both": ["collection", "--filter-controls", "--large-file"],
    "article_large": ["article", "--large-file"],
}
SETTINGS = dict(purpose="development replay", wcxb=wcxb.REV, manifest=protocol.PIN,
                baseline_sha256=BASE, columns=wcxb.COLUMNS, options=OPTIONS)


def baseline():
    wcxb.check_scoring()
    data = protocol.manifest()
    raw = protocol.ARCHIVE.read_bytes()
    require(digest(protocol.FROZEN.read_bytes()) == FROZEN and digest(raw) == BASE,
            "frozen comparison changed")
    report = json.loads(raw)
    protocol.verify(data, report, strict=True)
    return data, report


def native(binary, path, mode, *flags):
    # Same status policy and deadline as collections/run.py, with optional switches.
    try:
        proc = subprocess.run([binary, mode, path, "--text", *flags], capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        return "", "timeout"
    if proc.returncode == 1 and not proc.stdout.strip():
        return "", "abstain"
    if proc.returncode:
        return "", f"exit {proc.returncode}"
    try:
        return proc.stdout.decode("utf-8"), "ok"
    except UnicodeDecodeError:
        return "", "invalid UTF-8"


def compare(before, after, labels):
    old, new = wcxb.summary(before, labels), wcxb.summary(after, labels)
    wins = losses = changed = 0
    for a, b in zip(before, after, strict=True):
        # Compare word F1 exactly. Each reference has at least one word.
        difference = b[0] * (2*a[0] + a[1] + a[2]) - a[0] * (2*b[0] + b[1] + b[2])
        wins += difference > 0
        losses += difference < 0
        changed += a[-2:] != b[-2:]
    return dict(pages=len(after), wins=wins, losses=losses, ties=len(after)-wins-losses,
                changed=changed, delta=new["word"]["f1"] - old["word"]["f1"],
                baseline=old, candidate=new)


def summarize(pages, reference, readers):
    require(set(readers) == set(OPTIONS), "unexpected option combinations")
    scores = {}
    for name, (mode, *_) in OPTIONS.items():
        rows = readers[name]
        for page, row in zip(pages.values(), rows, strict=True):
            protocol.check_row(mode, page, row)
        scores[name] = {}
        for kind in ("all", "listing", "collection"):
            ids = [i for i, p in enumerate(pages.values()) if kind == "all" or p[0] == kind]
            labels = [p[-2:] for p in pages.values() if kind == "all" or p[0] == kind]
            scores[name][kind] = compare([reference[mode][i] for i in ids], [rows[i] for i in ids], labels)
    return scores


def verify(data, old, report):
    require(all(report[k] == v for k, v in SETTINGS.items()), "protocol or settings changed")
    require(report["spider"]["version"] == "spider 0.19.0" and
            re.fullmatch("[0-9a-f]{64}", report["spider"]["sha256"]), "invalid measured build")
    require(set(report["groups"]) == set(protocol.GROUPS), "unexpected groups")
    for name in protocol.GROUPS:
        group = report["groups"][name]
        require(group["ids"] == old[name]["ids"] and group["input_sha256"] == old[name]["input_sha256"],
                "page order or HTML digest changed")
        scores = summarize(data[name]["rows"], old[name]["readers"], group["readers"])
        require(scores == group["scores"], "scores or paired counts changed")


def run(binary, repo, data, old, expected=None):
    binary = binary.resolve(strict=True)
    info = wcxb.articles.binary_info(binary)
    if expected is None:
        require(info["version"] == "spider 0.19.0", "expected Spider 0.19.0 for measurement")
    report = dict(**SETTINGS, spider=info, python=platform.python_version(), groups={})
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for name in protocol.GROUPS:
            reference = old[name]
            readers = {key: [] for key in OPTIONS}
            ids, hashes = [], []
            for i, (key, item, html) in enumerate(protocol.fixtures(repo, data[name])):
                ids.append(key)
                hashes.append(digest(html))
                require(key == reference["ids"][i] and hashes[-1] == reference["input_sha256"][i],
                        "input differs from the frozen comparison")
                path.write_bytes(html)
                for option, args in OPTIONS.items():
                    readers[option].append(wcxb.count(item, *native(binary, path, *args)))
            scores = summarize(data[name]["rows"], reference["readers"], readers)
            group = dict(ids=ids, input_sha256=hashes, readers=readers, scores=scores)
            report["groups"][name] = group
    require(info == wcxb.articles.binary_info(binary), "executable changed during run")
    if expected is not None:
        require(report["groups"] == expected["groups"], "replay changed a digest, count, status or score")
        print(info, "matched all 648 recorded predictions")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--measure", action="store_true")
    action.add_argument("--verify", action="store_true")
    action.add_argument("--replay", type=Path, metavar="BINARY")
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--wcxb", type=Path)
    parser.add_argument("--output", type=Path, default=HERE / "results.json")
    args = parser.parse_args()
    if not args.verify and not args.wcxb:
        parser.error("--wcxb is required for measurement and replay")
    if args.measure and (not args.candidate or args.output.exists()):
        parser.error("provide --candidate and a new output path")
    data, old = baseline()
    if args.measure:
        report = run(args.candidate, args.wcxb, data, old)
        verify(data, old, report)
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, separators=(",", ":"))
            handle.write("\n")
    else:
        report = json.loads(args.output.read_bytes())
        verify(data, old, report)
        if args.replay:
            run(args.replay, args.wcxb, data, old, report)
    print(digest(args.output.read_bytes()), args.output)
    print("group option pages baseline_f1 candidate_f1 wins losses ties changed")
    for name in protocol.GROUPS:
        for option, kinds in report["groups"][name]["scores"].items():
            s = kinds["all"]
            print(name, option, s["pages"], *(round(s[k]["word"]["f1"], 6) for k in ("baseline", "candidate")),
                  s["wins"], s["losses"], s["ties"], s["changed"])


if __name__ == "__main__":
    main()
