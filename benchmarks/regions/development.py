"""Score a local Spider on the already measured WebMainBench regions, offline."""

import argparse
import json
import platform
import re
import subprocess
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import sleep

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import experiment as ex
from webmain.run import digest, f1, require

FIRST = "f6f3c2389fca96e998ff8e475c516d5a116f60a022e869c1c2f6cfe96af3a351"
METRICS = {"word": 1, "four": 4}
SPIDER = re.compile(r"spider [0-9]+\.[0-9]+\.[0-9]+")


def baseline():
    data = ex.select()
    frozen, _ = ex.check_freeze(ex.protocol(data))
    raw = (HERE / "results.json").read_bytes()
    # Pin the complete first report, including order and freeze, without resampling sites.
    require(digest(raw) == FIRST, "first report changed")
    first = json.loads(raw, object_pairs_hook=ex.unique)
    require(first["freeze_sha256"] == digest(frozen), "freeze changed")
    require(first["rows"].keys() == data["retained"].keys(), "wrong membership")
    return data, first["rows"]


def check_row(row, size):
    require(isinstance(row, list) and len(row) == 5, "invalid row")
    length, hits, four, status, sha = row
    require(all(type(n) is int and n >= 0 for n in (length, hits, four)), "invalid count")
    shorter = min(length, size)
    require(
        hits <= shorter and four <= min(hits, max(0, shorter - 3)) and (not four or hits >= 4),
        "impossible overlap",
    )
    require(status in ex.STATUSES and isinstance(sha, str) and ex.SHA.fullmatch(sha), "invalid result")
    if status == "ok":
        require(sha != digest(""), "empty output marked ok")
    else:
        require(not length and sha == digest(""), "nonempty failure")


def totals(deltas):
    return {
        "increased_pages": sum(d > 0 for d in deltas),
        "decreased_pages": sum(d < 0 for d in deltas),
        "unchanged_pages": deltas.count(0),
        "gained": sum(d for d in deltas if d > 0),
        "lost": -sum(d for d in deltas if d < 0),
    }


def summarize(current, prior, cohort):
    readers = {
        "candidate": current,
        "spider_0.33.0": {k: page["candidate"] for k, page in prior.items()},
        "trafilatura_2.4.0": {k: page["trafilatura"] for k, page in prior.items()},
    }
    scores, paired, candidate = {}, {}, {}
    for name, rows in readers.items():
        statuses = Counter(row[3] for row in rows.values())
        scores[name] = {
            "statuses": {s: statuses[s] for s in ex.STATUSES},
            "zero_tokens": sum(row[0] == 0 for row in rows.values()),
        }
        if name != "candidate":
            paired[name] = {
                "changed_outputs": sum(current[k][4] != rows[k][4] for k in rows),
                "length": totals([current[k][0] - rows[k][0] for k in rows]),
                "word_hits": totals([current[k][1] - rows[k][1] for k in rows]),
                "four_hits": totals([current[k][2] - rows[k][2] for k in rows]),
            }
        for metric, n in METRICS.items():
            values = {k: f1(row, cohort[k][5], n) for k, row in rows.items()}
            scores[name][metric] = {
                "site_f1": mean(ex.sites(values, cohort)),
                "page_f1": mean(values.values()),
            }
            if name == "candidate":
                candidate[metric] = values
                continue
            delta = {k: candidate[metric][k] - values[k] for k in rows}
            paired[name][metric] = {
                "site_difference": mean(ex.sites(delta, cohort)),
                "page_difference": mean(delta.values()),
                "better": sum(d > 0 for d in delta.values()),
                "worse": sum(d < 0 for d in delta.values()),
                "tied": sum(d == 0 for d in delta.values()),
            }
    return {
        "pages": len(current),
        "sites": len({row[0] for row in cohort.values()}),
        "readers": scores,
        "candidate_minus": paired,
    }


def report(name, sha, changes, prior, cohort, focus=False):
    require(SPIDER.fullmatch(name), "invalid version")
    require(ex.SHA.fullmatch(sha), "invalid binary digest")
    require(changes.keys() <= prior.keys() == cohort.keys(), "wrong page IDs")
    current = {k: page["candidate"] for k, page in prior.items()}
    for key, row in changes.items():
        check_row(row, cohort[key][5])
        require(row != current[key], "unchanged page in patch")
        if row[4] == current[key][4]:
            require(row[:3] == current[key][:3], "different counts on identical output")
        current[key] = row
    return {
        **({"mode": "--focus"} if focus else {}),
        "first_sha256": FIRST,
        "version": name,
        "binary_sha256": sha,
        "rows_sha256": ex.commitment(current),
        "changes": changes,
        "summary": summarize(current, prior, cohort),
    }


def observe_markdown(binary, path, words, md, focus=False):
    # A host that cannot start a process has no observation. Retry only a
    # failed launch, never a returned reader error, empty answer or timeout.
    flags = ["--focus", "--large-file"] if focus else ex.FLAGS
    try:
        for attempt in range(5):
            try:
                proc = subprocess.run([binary, "markdown", path, *flags],
                                      capture_output=True, timeout=ex.TIMEOUT, check=False)
                break
            except BlockingIOError:
                if attempt == 4:
                    raise
                sleep(0.1 * 2 ** attempt)
        if proc.returncode:
            blank = proc.returncode == 1 and not proc.stdout.strip()
            return ex.counts(words, "", "empty" if blank else "error")
        result = proc.stdout.decode()
        return ex.counts(words, result, "ok", md) if result.strip() else ex.counts(words, "", "empty")
    except subprocess.TimeoutExpired:
        return ex.counts(words, "", "timeout")
    except UnicodeError:
        return ex.counts(words, "", "error")


def measure(binary, full, data, prior, focus=False):
    plan = ex.protocol(data)
    require(platform.python_version() == plan["python"], "wrong Python version")
    for package in ("lxml", "markdown-it-py", "mdurl"):
        require(version(package) == plan["packages"][package], f"wrong {package} version")
    md = ex.engine()
    sha = digest(binary.read_bytes())
    name = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
    require(SPIDER.fullmatch(name), "invalid version")
    changes = {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for expected, (key, source, words) in zip(prior, ex.inputs(full, data), strict=True):
            require(expected == key, "page order changed")
            path.write_bytes(source.encode())
            row = observe_markdown(binary, path, words, md, focus)
            if row != prior[key]["candidate"]:
                changes[key] = row
    require(digest(binary.read_bytes()) == sha, "binary changed")
    return report(name, sha, changes, prior, data["retained"], focus)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("run", "verify", "replay"):
        mode.add_argument("--" + flag, type=Path, metavar="REPORT")
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--full", type=Path)
    parser.add_argument("--focus", action="store_true", help="measure or verify --focus instead of --main")
    args = parser.parse_args()
    if args.verify and (args.spider or args.full):
        parser.error("--verify takes only the saved report")
    if not args.verify and not (args.spider and args.full):
        parser.error("provide --spider and --full for a run or replay")
    if args.run:
        require(not args.run.exists(), "provide a new report path")
    data, prior = baseline()
    if not args.run:
        saved = json.loads((args.verify or args.replay).read_bytes(), object_pairs_hook=ex.unique)
        expected = report(
            saved["version"], saved["binary_sha256"], saved["changes"], prior, data["retained"], args.focus
        )
        require(saved == expected, "report drift")
        if args.verify:
            print(json.dumps(saved["summary"], indent=2))
            return
    now = measure(args.spider.resolve(strict=True), args.full, data, prior, args.focus)
    if args.replay:
        require(now["changes"] == saved["changes"], "reader status, count or output digest changed")
        print(now["version"], "matched", saved["version"], "on all", len(prior), "pages")
    else:
        ex.base.save(args.run, now)
        print(json.dumps(now["summary"], indent=2))


if __name__ == "__main__":
    main()
