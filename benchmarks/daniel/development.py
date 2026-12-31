"""Replay a development build on all known DAnIEL pages. No new holdout claims."""

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import experiment as original
from experiment import digest, f1, require

FIRST = "244e219513d705ba0d42db21ac3124d0e6ecd907e617c33791f1a0a56619b13e"


def baseline():
    data = original.select()
    frozen, _ = original.freeze_bytes()
    raw = (HERE / "results.json").read_bytes()
    require(digest(raw) == FIRST, "first report changed")
    recorded = json.loads(raw, object_pairs_hook=original.unique)
    original.verify(recorded, data["retained"], frozen)
    return data, recorded["rows"]


def score(rows, cohort):
    result = {}
    for n, name in ((1, "word"), (4, "four")):
        values = {key: f1(row, cohort[key][4], n) for key, row in rows.items()}
        result[name] = {
            "by_site": mean(original.sites(values, cohort)),
            "by_page": mean(values.values()),
        }
    status = Counter(row[3] for row in rows.values())
    result["statuses"] = {s: status[s] for s in original.STATUSES}
    return result


def report(version, changes, cohort, old):
    require(re.fullmatch(r"spider 0\.\d+\.\d+", version), "unexpected CLI version")
    require(list(changes) == sorted(changes) and changes.keys() <= old.keys(), "bad keys")
    before = {key: row["candidate"] for key, row in old.items()}
    require(all(changes[key] != before[key] for key in changes), "unchanged row")
    now = {**before, **changes}
    for row in now.values():
        require(type(row) is list and len(row) == 5, "bad observation")
    # Reuse every count, status, digest and cohort check from the locked scorer.
    combined = {key: {**row, "candidate": now[key]} for key, row in old.items()}
    original.summarize(combined, cohort)
    paired = Counter()
    for key, obs in now.items():
        size = cohort[key][4]
        gain = f1(obs, size, 1) - f1(before[key], size, 1)
        paired["higher" if gain > 0 else "lower" if gain < 0 else "tied"] += 1
    return {
        "baseline_sha256": FIRST,
        "version": version,
        "changes": changes,
        "current": score(now, cohort),
        "baseline": score(before, cohort),
        "words_vs_baseline": {k: paired[k] for k in ("higher", "lower", "tied")},
    }


def evaluate(path, archive, data, old):
    spider = path.resolve(strict=True)
    version = subprocess.check_output([spider, "--version"], text=True, timeout=15).strip()
    binary = digest(spider.read_bytes())
    pages = original.load_pages(archive, data)
    changes = {}
    with TemporaryDirectory() as folder:
        path = Path(folder) / "page.html"
        for key, row in old.items():
            raw, gold = pages[key]
            path.write_bytes(raw)
            obs = original.observe("candidate", {"candidate": spider}, path, gold)
            if obs != row["candidate"]:
                changes[key] = obs
    require(digest(spider.read_bytes()) == binary, "reader changed during replay")
    print("Executable SHA-256", binary)
    return report(version, changes, data["retained"], old)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for option in ("measure", "replay", "verify"):
        mode.add_argument("--" + option, type=Path, metavar="REPORT")
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if bool(args.spider) != bool(args.archive) or bool(args.verify) == bool(args.spider):
        parser.error("supply --spider and --archive only for measurement or replay")
    data, old = baseline()
    if args.measure:
        result = evaluate(args.spider, args.archive, data, old)
        original.base.save(args.measure, result)
    else:
        raw = (args.replay or args.verify).read_bytes()
        result = json.loads(raw, object_pairs_hook=original.unique)
        check = report(result["version"], result["changes"], data["retained"], old)
        require(check == result, "summary drift")
        if args.replay:
            fresh = evaluate(args.spider, args.archive, data, old)
            fresh["version"] = result["version"]
            require(fresh == result, "page counts, status or output changed")
            print("Matched all 1,171 pages")
    print(json.dumps({k: v for k, v in result.items() if k != "changes"}, indent=2))


if __name__ == "__main__":
    main()
