"""Replay the previously scored 295 articles, leaving the first run immutable."""

import argparse
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run
from run import digest, require, wcxb

DELTA = HERE / "development.json"
PIN = "5c8f4c3b6c3a1bc8089b1952ae5a836eba15d4dfee51f645bb435a8e5eb5be18"
RELEASE = "spider 0.23.0"


def previous():
    cohort = run.select()
    wcxb.check_scoring()
    report = json.loads(run.ARCHIVE.read_bytes())
    for file in (run.FROZEN, run.ARCHIVE):
        require(
            f"{digest(file.read_bytes())}  {file.name}"
            in (HERE / "results.sha256").read_text().splitlines(),
            "first-run archive changed",
        )
    run.verify(report, cohort, run.frozen())
    return cohort, report


def measure(binary, repo, cohort, report):
    info = wcxb.articles.binary_info(binary)
    _, pages = run.materialize(repo, cohort)
    changes = {}
    rows = report["readers"]["candidate"]["rows"]
    with TemporaryDirectory() as temp:
        path = Path(temp) / "page.html"
        for (key, item, html), old in zip(pages, rows, strict=True):
            path.write_bytes(html)
            row = wcxb.count(item, *wcxb.articles.extract(binary, path))
            if row != old:
                changes[key] = row
    require(wcxb.articles.binary_info(binary) == info, "binary changed during replay")
    return info, changes


def analyze(changes, report):
    rows = report["readers"]["candidate"]["rows"].copy()
    require(set(changes) <= set(report["ids"]), "unexpected changed ID")
    improved, worse, tied = [], [], []
    for key, new in changes.items():
        i = report["ids"].index(key)
        old = rows[i]
        require(new != old and len(new) == len(wcxb.COLUMNS), "unexpected change")
        hit, extra, missing, quad, plus, minus, exact, yes, no, status, sha = new
        require(all(type(n) is int and n >= 0 for n in new[:-2]), "invalid count")
        require(
            hit + missing == old[0] + old[2] and quad + minus == old[3] + old[5],
            "reference counts changed",
        )
        require(
            exact in (0, 1) and (not exact or extra + missing + plus + minus == 0),
            "wrong exact status",
        )
        fixture = report["fixtures"][key]
        require(yes <= fixture[-2] and no <= fixture[-1], "invalid snippet count")
        require(
            status == "ok" and re.fullmatch("[0-9a-f]{64}", sha) and sha != digest(b""),
            "changed output must include text",
        )
        f1 = wcxb.word_scores(old)[2]
        revised = wcxb.word_scores(new)[2]
        (improved if revised > f1 else worse if revised < f1 else tied).append(key)
        rows[i] = new
    return dict(
        improved=improved,
        worse=worse,
        tied=tied,
        scores=run.summary(rows, report["fixtures"]),
    )


def verify(data, report):
    require(data["first_run"] == digest(run.ARCHIVE.read_bytes()), "first-run mismatch")
    require(data["summary"] == analyze(data["changes"], report), "incorrect summary")
    require(
        data["reader"]["version"] == RELEASE
        and re.fullmatch("[0-9a-f]{64}", data["reader"]["sha256"]),
        "unexpected build",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--verify", action="store_true")
    action.add_argument("--replay", type=Path)
    action.add_argument("--create", type=Path)
    action.add_argument("--diagnose", type=Path)
    parser.add_argument("--wcxb", type=Path)
    args = parser.parse_args()
    if args.verify == bool(args.wcxb):
        parser.error("supply --wcxb only for live checks")
    cohort, report = previous()
    if args.verify or args.replay:
        raw = DELTA.read_bytes()
        require(digest(raw) == PIN, "development results changed")
        saved = json.loads(raw)
        verify(saved, report)
        print("Verified derived scores", saved["summary"])
        if args.verify:
            return
    binary = (args.replay or args.create or args.diagnose).resolve(strict=True)
    info, changes = measure(binary, args.wcxb, cohort, report)
    if args.replay:
        drift = [k for k in cohort if changes.get(k) != saved["changes"].get(k)]
        require(not drift, f"status, counts or output drift on {drift}")
        print("Matched all 295 development pages", info)
        return
    data = dict(
        reader=info,
        first_run=digest(run.ARCHIVE.read_bytes()),
        changes=changes,
        summary=analyze(changes, report),
    )
    print(info, data["summary"])
    if args.create:
        verify(data, report)
        run.save(DELTA, data)


if __name__ == "__main__":
    main()
