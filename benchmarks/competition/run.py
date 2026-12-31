"""Run all five comparisons on each CLI build, or verify archived measurements offline."""
import argparse
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TASKS = ("values", "links", "metadata", "sitemap", "tables")
KEYS = ("scrapling", "scrapy", "trafilatura", "scrapy", "markdownify")
LIBRARIES = ("scrapling", "lxml", "scrapy", "trafilatura", "markdownify", "cmarkgfm", "beautifulsoup4")
ARCHIVE = HERE / "results.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(path):
    exe = path.resolve(strict=True)
    report = {"sha256": digest(exe), "version": subprocess.check_output(
        [exe, "--version"], text=True, timeout=10).strip()}
    for task in TASKS:
        raw = subprocess.check_output([sys.executable, "-I", "-B", HERE / (task + ".py"), exe],
                                      timeout=120)
        report[task] = json.loads(raw)
    if digest(exe) != report["sha256"]:
        raise ValueError("Spider executable changed while measuring")
    return report


def equal(got, want, label):
    if got != want:
        raise ValueError(f"{label}: expected {want}, got {got}")


def timing(data, n):
    key = next(k for k in ("ns", "samples_ns", "samples_ms") if k in data)
    raw = data[key]
    equal(len(raw), n, "sample count")
    if not all(isinstance(t, (float, int)) and not isinstance(t, bool)
               and t > 0 and math.isfinite(t) for t in raw):
        raise ValueError("invalid duration")
    ms = median(raw) if key == "samples_ms" else median(raw) / 1e6
    if not math.isclose(data["median_ms"], ms, abs_tol=0.00005001):
        raise ValueError("median does not match the samples")


def scores(row):
    return [row["values"]["spider"]["exact"], row["links"]["spider"]["correct"],
            row["metadata"]["spider"]["correct"], row["sitemap"]["spider"]["correct"],
            row["tables"]["spider"]["passed"]]


def check(row):
    for task, other in zip(TASKS, KEYS, strict=True):
        case = row[task]
        for key in ("spider", other):
            timing(case[key], {"values": 12, "links": 7}.get(task, 5))
    values = row["values"]
    timing(values["lxml"], 12)
    for engine in values.values():
        equal(engine["exact"], 1000, "list size")
        if engine["output_bytes"] <= 0:
            raise ValueError("empty result")
    if "spider_values" in values:
        timing(values["spider_values"], 12)
        equal(values["spider_values"]["output_bytes"], values["scrapling"]["output_bytes"] + 1,
              "JSON strings with trailing LF")
    links = row["links"]
    equal(len(links["expected"]), 4, "expected links")
    for key in ("scrapy", "spider"):
        paths = links[key]["paths"]
        equal(links[key]["correct"], sum(a == b for a, b in zip(paths, links["expected"])), key)
        if key == "scrapy" or links["custom_attribute"]:
            equal(paths, links["expected"], key)
    meta = row["metadata"]
    equal(meta["total"], 16, "metadata fields")
    for key in ("trafilatura", "spider", "spider_batch"):
        if key not in meta:
            continue
        timing(meta[key], 5)
        actual = meta[key]["actual"]
        equal(set(actual), set(meta["expected"]), key)
        correct = sum(a == b for case, expected in meta["expected"].items()
                      for a, b in zip(actual[case], expected, strict=True))
        equal(meta[key]["correct"], correct, key)
    for task, other, failures, score, total in (
            ("sitemap", "scrapy", "mismatches", "correct", 7),
            ("tables", "markdownify", "failed", "passed", 12)):
        data = row[task]
        equal(data["cases"], total, task)
        for key in (other, "spider", "spider_batch"):
            if key not in data:
                continue
            run = data[key]
            equal(run[score] + len(set(run[failures])), total, key)
            if "alternates" in run:
                timing(run["alternates"], 5)
    if "spider_batch" in meta or "spider_batch" in row["tables"]:
        timing(row["tables"]["spider_batch"], 5)
        equal(row["tables"]["spider_batch"]["failed"], row["tables"]["spider"]["failed"], "batch tables")
        equal(meta["spider_batch"]["actual"], meta["spider"]["actual"], "batch metadata")


def verify(report):
    rows = report["rounds"]
    equal(len(rows), 6, "baseline plus five passes")
    equal(len({r["sha256"] for r in rows}), len(rows), "distinct builds")
    for script, sha in report["drivers"].items():
        equal(digest(HERE / script), sha, script)
    equal(set(report["drivers"]), {name + ".py" for name in (*TASKS, "batch")}, "drivers")
    equal(rows[0]["version"], "spider 0.9.0", "baseline")
    equal(rows[-1]["version"], "spider 0.10.0", "final")
    expected = [1000, 0, 5, 3, 0]
    for i, row in enumerate(rows):
        check(row)
        if i:
            expected[i - 1] = [1000, 4, 16, 7, 12][i - 1]
        equal(scores(row), expected, f"round {i}")
        equal("spider_values" in row["values"], i >= 1, "compact list")
        equal("spider_batch" in row["metadata"], i == 5, "batch mode")
        equal("alternates" in row["sitemap"]["spider"], i >= 4, "alternate URLs")
        equal(row["links"]["custom_attribute"], i >= 2, "custom attributes")
        for task, other, key in zip(TASKS, KEYS, ("exact", "correct", "correct", "correct", "passed"), strict=True):
            equal(row[task][other][key], rows[0][task][other][key], other)
    print("Verified five passes, sample medians, labels and the benchmark driver hashes.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--verify", action="store_true")
    group.add_argument("--spider", nargs="+", type=Path, help="one or more builds in order")
    parser.add_argument("--require-complete", action="store_true",
                        help="require complete results from each current build")
    args = parser.parse_args()
    if args.verify and args.require_complete:
        parser.error("--require-complete needs --spider")
    if args.verify:
        verify(json.loads(ARCHIVE.read_bytes()))
        return
    result = dict(system=platform.system(), machine=platform.machine(), python=platform.python_version(),
                  libraries={k: version(k) for k in LIBRARIES},
                  drivers={k + ".py": digest(HERE / (k + ".py")) for k in (*TASKS, "batch")},
                  rounds=[])
    for i, path in enumerate(args.spider):
        row = measure(path)
        check(row)
        print(f"{i} {row['version']} {scores(row)}", file=sys.stderr)
        if args.require_complete:
            equal(scores(row), [1000, 4, 16, 7, 12], "correctness targets")
            if ("spider_values" not in row["values"] or not row["links"]["custom_attribute"]
                    or "spider_batch" not in row["metadata"] or "alternates" not in row["sitemap"]["spider"]):
                raise ValueError("current Spider modes missing")
        result["rounds"].append(row)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
