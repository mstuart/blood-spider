"""Verify the 0.14 Dragnet archive or replay its 492 pages with a Spider build."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run

HERE = Path(__file__).resolve().parent
REPORT = HERE / "layouts.json"
REPORT_PIN = "04057516f46a17c89ad5890274bbf7d675c29abdc658e22232afb8533fa041ba"
FROZEN = "c940860cc952c42b68e2216670fb2a5a0a3b784370331971453d1f67a4fe9bd7"
SPLITS = ("dev", "holdout")


def reference(split):
    raw = (HERE / f"{split}.json").read_bytes()
    run.check(sha256(raw).hexdigest() == run.ARCHIVE_PINS[split], f"{split} reference drift")
    return json.loads(raw)["readers"]["spider"]


def measure(binary, repo):
    pages = {k: v for split in SPLITS for k, v in run.selection(split).items()}
    meta = run.labels(repo)
    refs = {s: reference(s)["rows"] for s in SPLITS}
    report = {"executable": run.articles.binary_info(binary), "changes": {s: {} for s in SPLITS}}
    results = {s: [] for s in SPLITS}
    seen = {s: [] for s in SPLITS}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.html"
        for key, html in run.files(repo, "html"):
            if key not in pages:
                continue
            site, split, body_sha, label_sha, length = pages[key]
            label = meta[key]
            tokens = run.articles.TOKEN.findall(label["text"])
            run.check(run.digest(run.domain(run.url_key(label["url"])[0]))[:16] == site and
                      run.digest(html) == body_sha and run.digest(label["text"]) == label_sha and
                      len(tokens) == length, "source or reference changed")
            path.write_bytes(html.encode())
            text, status = run.articles.extract(binary, path)
            if status == "ok" and not text.strip():
                status = "empty"
            row = [*run.articles.compare(tokens, run.articles.TOKEN.findall(text)), status, run.digest(text)]
            index = len(results[split])
            if row != refs[split][index]:
                report["changes"][split][str(index)] = row
            results[split].append(row)
            seen[split].append(key)
    for split in SPLITS:
        run.check(seen[split] == list(run.selection(split)), "unexpected input order")
    report["scores"] = {s: run.scores(results[s]) for s in SPLITS}
    run.check(run.articles.binary_info(binary) == report["executable"], "binary changed")
    return report


def verify(report):
    info = report["executable"]
    run.check(info["version"] == "spider 0.14.0" and info["sha256"] == FROZEN,
              "wrong build metadata")
    run.check(set(report["changes"]) == set(SPLITS), "unknown split")
    for split in SPLITS:
        pages = list(run.selection(split).values())
        rows = reference(split)["rows"]
        changed = report["changes"][split]
        run.check(len(changed) == (0 if split == "dev" else 10), "unexpected number of changes")
        for key, row in changed.items():
            i = int(key)
            run.check(0 <= i < len(rows) and key == str(i) and rows[i][4] == "abstain",
                      "a previously successful result changed")
            match, extra, missing, exact, status, digest = row
            run.check(all(type(n) is int and n >= 0 for n in row[:4]), "bad gram count")
            run.check(match > 0 and match + missing == max(1, pages[i][-1] - 3), "bad reference size")
            run.check(exact in (0, 1) and (not exact or extra + missing == 0), "invalid exact match")
            run.check(status == "ok" and re.fullmatch("[0-9a-f]{64}", digest) and digest != run.digest(""),
                      "invalid recovered result")
            rows[i] = row
        run.check(run.scores(rows) == report["scores"][split], "score drift")


def archived():
    raw = REPORT.read_bytes()
    run.check(sha256(raw).hexdigest() == REPORT_PIN, "layout archive changed")
    report = json.loads(raw)
    verify(report)
    return report


def compare(report, prior):
    # Both sets of changes use the same pinned 0.13 rows as their base.
    # Equality therefore covers unchanged pages as well as the ten recoveries.
    for split in SPLITS:
        actual, expected = report["changes"][split], prior["changes"][split]
        mismatches = sorted(int(i) for i in actual.keys() | expected.keys()
                            if actual.get(i) != expected.get(i))
        run.check(not mismatches, f"{split} layout rows differ at indices {mismatches}")
    run.check(report["scores"] == prior["scores"], "replayed scores differ")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--dragnet", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if bool(args.spider) != bool(args.dragnet) or (args.output and not args.spider):
        parser.error("supply both --spider and --dragnet to replay")
    if args.output and args.output.exists():
        parser.error("choose a new output file")
    report = archived()
    if args.spider:
        replay = measure(args.spider.resolve(strict=True), args.dragnet)
        compare(replay, report)
        report = replay
        if args.output:
            with args.output.open("x") as out:
                json.dump(report, out, indent=2)
                out.write("\n")
    print("Verified layout recovery on 492 previously scored pages", report["executable"], report["scores"])
