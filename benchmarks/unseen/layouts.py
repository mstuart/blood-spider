"""Check the 0.14 layout changes against the two frozen 0.13 Dragnet splits."""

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
    run.check(info["version"] == "spider 0.14.0" and re.fullmatch("[0-9a-f]{64}", info["sha256"]),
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--dragnet", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.spider and args.dragnet:
        report = measure(args.spider.resolve(strict=True), args.dragnet)
        verify(report)
        if args.output:
            with args.output.open("x") as out:
                json.dump(report, out, indent=2)
                out.write("\n")
        else:
            prior = json.loads(REPORT.read_bytes())
            verify(prior)
            run.check(report["changes"] == prior["changes"], "new outputs differ from approved changes")
    elif args.spider or args.dragnet or args.output:
        parser.error("supply both --spider and --dragnet to measure")
    else:
        report = json.loads(REPORT.read_bytes())
        verify(report)
    print("Verified layout recovery on 492 previously scored pages", report["scores"])
