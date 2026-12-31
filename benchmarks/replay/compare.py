"""Compare journal recording and export on two Spider binaries."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import statistics
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run as fixture
from run import require

ROUNDS = 8
KEYS = ["before", "after"]
FIELDS = ["record_ms", "export_median_ms", "live_median_ms", "journal_bytes"]


def sources():
    return {name: sha256((HERE / name).read_bytes()).hexdigest()
            for name in ("run.py", "compare.py")}


def throttles():
    try:
        lines = Path("/sys/fs/cgroup/cpu.stat").read_text().splitlines()
        return int(dict(line.split() for line in lines)["nr_throttled"])
    except (KeyError, ValueError, OSError):
        return None


def order(i):
    return KEYS[::-1] if i % 2 else KEYS


def measure(paths):
    trials = []
    for i in range(ROUNDS):
        for key in order(i):
            with tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                start = throttles()
                report = fixture.measure(paths[key].resolve(strict=True), directory)
                stop = throttles()
                quota = None if start is None or stop is None else stop - start
                manifest = json.loads((directory / "journal" / "manifest.json").read_bytes())
                report["summary"] = fixture.summarize(report)
                trials.append({"round": i, "build": key, "format": manifest["version"],
                               "throttles": quota, "report": report})
    return {"sources": sources(), "trials": trials}


def summarize(data):
    require(data["sources"] == sources(), "benchmark source changed")
    trials = data["trials"]
    schedule = [(i, key) for i in range(ROUNDS) for key in order(i)]
    require([(r["round"], r["build"]) for r in trials] == schedule, "incomplete pairs")
    rows = {key: [] for key in KEYS}
    builds = {}
    for trial in trials:
        report = trial["report"]
        key = trial["build"]
        info = {k: report[k] for k in ("version", "binary_sha256", "system", "machine", "python")}
        require(builds.setdefault(key, info) == info, "binary or platform changed")
        require(trial["format"] == (2 if key == "before" else 4), "unexpected journal format")
        require(trial["throttles"] is None or trial["throttles"] >= 0, "invalid cgroup reading")
        require(report["summary"] == fixture.summarize(report), "run summary changed")
        require(report["journal_bytes"] > 0, "empty journal")
        rows[key].append({
            "record_ms": report["record"]["ns"] / 1e6,
            "journal_bytes": report["journal_bytes"],
            **{mode + "_median_ms": statistics.median(
                v["ns"] for pair in report["pairs"] for v in pair if v["mode"] == mode
            ) / 1e6 for mode in ("export", "live")},
        })
    require(builds["before"]["binary_sha256"] != builds["after"]["binary_sha256"], "same binary")
    result = {}
    for name in FIELDS:
        a, b = [[record[name] for record in rows[key]] for key in KEYS]
        result[name] = {
            "before": round(statistics.median(a), 3),
            "after": round(statistics.median(b), 3),
            "paired_ratio": round(statistics.median(y / x for x, y in zip(a, b)), 4),
            "after_lower": sum(y < x for x, y in zip(a, b)),
        }
    events = [r["throttles"] for r in trials]
    return {"builds": builds, "metrics": result,
            "cgroup_throttles": None if None in events else sum(events)}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--verify", type=Path)
    action.add_argument("--run", type=Path)
    cli.add_argument("--before", type=Path)
    cli.add_argument("--after", type=Path)
    args = cli.parse_args()
    if args.verify:
        report = json.loads(args.verify.read_bytes())
        require(summarize(report) == report["summary"], "summary changed")
    else:
        if not args.before or not args.after:
            cli.error("supply --before and --after")
        report = measure({"before": args.before, "after": args.after})
        report["summary"] = summarize(report)
        with args.run.open("x") as output:
            json.dump(report, output, separators=(",", ":"))
            output.write("\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
