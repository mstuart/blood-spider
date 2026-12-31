"""Compare development prose builds on the published Russian news selection."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from ispras import compare as study
from webmain.run import digest, engine, f1, require

FIRST = "a17d76b3ab4838011c66c57377b807027055fd5412b4ccfceb25c2b279e41b3a"
MODES = ("candidate_text", "candidate_md")


def reference():
    raw = (HERE / "results.json").read_bytes()
    require(digest(raw) == FIRST, "expected the original five-reader report")
    data = study.select()
    study.check_freeze(study.protocol(data))
    return data, study.load(raw)["rows"]


def check_rows(rows, first):
    require(isinstance(rows, dict) and list(rows) == list(first), "wrong page selection or order")
    for page in rows.values():
        require(isinstance(page, dict) and tuple(page) == MODES, "wrong reader modes")


def analyze(rows, first, cohort):
    check_rows(rows, first)
    # Reuse the frozen readers and the complete observation validator.
    comparison = {k: {**first[k], **page} for k, page in rows.items()}
    scores = study.summarize(comparison, cohort)
    readers = {name: scores["readers"][name] for name in MODES}
    return {"modes": readers, "against_trafilatura": {
        name: scores["paired"][f"{name}_minus_trafilatura_{name.split('_')[1]}"] for name in MODES
    }}


def differences(rows, base, cohort):
    check_rows(rows, base)
    results = {}
    for name in MODES:
        result = {"changed": sum(page[name] != base[k][name] for k, page in rows.items())}
        for n in (1, 4):
            def scores(samples):
                return {k: f1(page[name], cohort[k][5], n) for k, page in samples.items()}

            result[str(n)] = study.contrast(scores(rows), scores(base), cohort)
        results[name] = result
    return results


def measure(binary, source, data):
    from ispras import screen

    before = digest(binary.read_bytes())
    label = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
    rows = {}
    md = engine()
    with TemporaryDirectory() as tmp:
        page = Path(tmp) / "page.html"
        for key, html, words in screen.inputs(source, data):
            require(key not in rows, "duplicate input")
            page.write_bytes(html.encode())
            rows[key] = {
                name: study.observe(name, {"candidate": binary}, None, page, words, md) for name in MODES
            }
    require(before == digest(binary.read_bytes()), "binary changed")
    return label, before, rows


def build(label, binary, rows, data, first):
    require(re.fullmatch(r"spider 0\.\d+\.\d+", label), "wrong version")
    require(study.publishers.sha(binary), "invalid binary digest")
    body = {
        "first_report": FIRST, "version": label, "binary": binary, "rows": rows,
        "summary": analyze(rows, first, data["retained"]),
    }
    return {**body, "sha256": study.commitment(body)}


def checked(path, data, first):
    saved = study.load(path.read_bytes())
    expected = build(saved["version"], saved["binary"], saved["rows"], data, first)
    require(study.commitment(saved) == study.commitment(expected), "development report drift")
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ("measure", "verify", "replay"):
        mode.add_argument("--" + name, type=Path, metavar="REPORT")
    parser.add_argument("--against", type=Path, help="Development report (default 0.39.0)")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--spider", type=Path)
    args = parser.parse_args()
    if args.verify and (args.source or args.spider):
        parser.error("verification does not use sources or binaries")
    if not args.verify and not (args.source and args.spider):
        parser.error("measurement and replay require --source and --spider")
    data, first = reference()
    if args.verify or args.replay:
        report = checked(args.verify or args.replay, data, first)
    if not args.verify:
        version, binary, rows = measure(args.spider.resolve(strict=True), args.source, data)
        if args.replay:
            require(version == report["version"] and rows == report["rows"], "reader output changed")
            print("Reproduced", len(rows) * len(MODES), "predictions with", binary)
            return
        report = build(version, binary, rows, data, first)
    base = first
    previous = "spider 0.39.0"
    if args.against:
        earlier = checked(args.against, data, first)
        base, previous = earlier["rows"], earlier["version"]
    change = differences(report["rows"], base, data["retained"])
    if args.measure:
        with args.measure.open("x", encoding="utf-8") as out:
            json.dump(report, out, separators=(",", ":"), allow_nan=False)
            out.write("\n")
    print(json.dumps({**report["summary"], "baseline": previous, "change": change}, indent=2))


if __name__ == "__main__":
    main()
