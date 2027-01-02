"""Rebuild and verify the combined reader reports from shared rows and fresh observations.

Use --build SHA256 --file PATH to verify another build. Add --record FOLDER
to create PATH from the six measured reports after checking each protocol.
With --json or --markdown, stdout contains one report only after every check succeeds.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
PRIOR = BENCH / "wcxb/boundaries"
PIN = "76f6be70c9706e969c4a6f110fe13466feca1837fdd3ac2ab22a2f55a78b235c"
sys.path.insert(0, str(BENCH))
# The archived WCXB scripts share short module names. Import the article
# protocol first, in the same order as the standalone comparison.
sys.path.insert(0, str(BENCH / "wcxb/guides65"))
import article_next
from regions import efficiency
from wcxb.mixed_sites import intervals70
from wcxb.mixed_sites import next as mixed
from webmain.run import digest, require

REPORTS = ("articles", "mixed", "replay", "go", "efficiency", "regions")
WITH_CPU = ("articles", "mixed", "go")


def unique(pairs):
    mapping = dict(pairs)
    require(len(mapping) == len(pairs), "duplicate key")
    return mapping


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def checksum(data):
    return digest(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False))


def prior(name, build=PIN):
    # Reuse a page only when its status, counts and output digest all match.
    if name == "regions":
        data = load(BENCH / "regions/focus69.json")
        data.update(binary_sha256=build, version="spider 0.70.0")
    else:
        data = load(PRIOR / (name + ".json"))
        if name == "articles":
            data["identity"]["spider"]["sha256"] = build
        elif name == "mixed":
            data["identity"]["binary_sha256"]["after"] = build
        elif name == "efficiency":
            data["binary_sha256"] = build
        else:
            data["spider"]["sha256"] = build
    return data


def observations(name, report):
    if name == "regions":
        return {}
    if name == "mixed":
        return {key: group["passes"] for key, group in report["groups"].items()}
    keys = ["passes"]
    if name == "replay":
        keys.append("isolated_pss_kib")
    return {key: report[key] for key in keys}


def region_delta(changes):
    # Both reports are relative to the first run. Null restores its original row.
    old = prior("regions")["changes"]
    delta = {k: row for k, row in changes.items() if row != old.get(k)}
    delta.update({k: None for k in sorted(old.keys() - changes.keys())})
    return delta


def record(folder, build=PIN):
    require(re.fullmatch("[0-9a-f]{64}", build), "invalid build digest")
    result = {"spider": build}
    for name in REPORTS:
        data = load(folder / (name + ".json"))
        entry = {"sha256": checksum(data), "samples": observations(name, data)}
        if name != "regions" or build != PIN:
            entry["summary"] = data["summary"]
        if build != PIN:
            if name in WITH_CPU:
                cpu = data["cpu"]
                require(type(cpu) is int and cpu >= 0 and cpu == result.setdefault("cpu", cpu),
                        "invalid or inconsistent CPU")
            if name == "articles":
                entry["changes"] = {k: data["changes"][k] for k in ("default", "resolve_streams")}
            elif name in ("replay", "go"):
                baseline = prior(name)
                require(data["ids"] == baseline["ids"], "replay pages changed")
                rows = zip(data["ids"], baseline["rows"]["article"], data["rows"]["article"], strict=True)
                delta = {key: new for key, old, new in rows if new != old}
                if delta:
                    entry["article_changes"] = delta
            elif name == "mixed":
                entry["changes"] = {k: g["changes"]["after"] for k, g in data["groups"].items()}
            elif name == "regions":
                entry.update(changes=region_delta(data["changes"]), rows_sha256=data["rows_sha256"])
            elif name == "efficiency":
                entry["spider_changes"] = data["spider_changes"]
        result[name] = entry
    return result


def reconstruct(name, entry, build=PIN, cpu=None):
    report = prior(name, build)
    samples = entry["samples"]
    if build != PIN:
        if name in WITH_CPU:
            require(type(cpu) is int and cpu >= 0, "invalid CPU")
            report["cpu"] = cpu
        if name == "articles":
            for mode in ("default", "resolve_streams"):
                report["changes"][mode] = entry["changes"][mode]
        elif name in ("replay", "go"):
            changes = entry.get("article_changes", {})
            require(changes.keys() <= set(report["ids"]), "unknown replay page")
            rows = report["rows"]["article"]
            for i, key in enumerate(report["ids"]):
                if key in changes:
                    rows[i] = changes[key]
        elif name == "regions":
            report["rows_sha256"] = entry["rows_sha256"]
            for key, row in entry["changes"].items():
                if row is None:
                    require(key in report["changes"], "unknown region reversion")
                    del report["changes"][key]
                else:
                    report["changes"][key] = row
        elif name == "efficiency":
            report["spider_changes"] = entry["spider_changes"]
    if name == "mixed":
        for key, group in report["groups"].items():
            group["passes"] = samples[key]
            if build != PIN:
                group["changes"]["after"] = entry["changes"][key]
    elif name != "regions":
        for key in observations(name, report):
            report[key] = samples[key]
    if name != "regions" or build != PIN:
        report["summary"] = entry["summary"]
    require(samples == observations(name, report), name + " samples changed")
    require(entry["sha256"] == checksum(report), name + " differs from the measured report")
    return report


def check_overlap(data):
    # Check the full row, including the output digest. A reversion in the
    # 775-page report means restoring the 0.69 row, not the replay row.
    _, baseline, _ = article_next.archive()
    expected = baseline["default"] | data["articles"]["changes"]["default"]
    for name in ("replay", "go"):
        report = prior(name)
        rows = dict(zip(report["ids"], report["rows"]["article"], strict=True))
        delta = {key: expected[key] for key, row in rows.items() if expected[key] != row}
        require(delta == data[name].get("article_changes", {}), "article replay drift")

    # Timing uses the same 128 focus outputs as the full regional run.
    first = load(BENCH / "regions/results.json")["rows"]
    old = prior("regions")["changes"]
    changes = data["regions"]["changes"]
    stamps = {}
    sample = set(efficiency.sample(first))
    for key, row in changes.items():
        require(key in first, "unknown region")
        original = first[key]["candidate"]
        before = old.get(key, original)
        after = original if row is None else row
        require(after[4] != before[4] or after[:3] == before[:3], "changed counts on identical output")
        if key in sample and after[3:] != before[3:]:
            stamps[key] = after[3:]
    require(stamps == data["efficiency"]["spider_changes"], "region timing drift")


def verify(data, folder, build=PIN, *, progress=None):
    keys = {"spider", *REPORTS}
    if build != PIN:
        keys.add("cpu")
    require(data["spider"] == build and set(data) == keys, "wrong build or report set")
    summaries = {}
    for name in REPORTS:
        path = folder / (name + ".json")
        report = reconstruct(name, data[name], build, data.get("cpu"))
        summaries[name] = report["summary"]
        path.write_text(json.dumps(report), encoding="utf-8")
    require(checksum(record(folder, build)) == checksum(data), "unexpected observations")
    if build != PIN:
        check_overlap(data)

    def check(name, script, *args):
        subprocess.run([sys.executable, "-IBS", BENCH / script, "--verify", folder / (name + ".json"),
                        *args], check=True, stdout=subprocess.DEVNULL)
        print("Verified", name, file=progress, flush=True)

    check("articles", "wcxb/guides65/article_next.py", "--sha256", build)
    report = load(folder / "mixed.json")
    summary = report.pop("summary")
    sources = mixed.archive()
    expected = mixed.summarize(report, mixed.identity(build, "0.70.0"), sources)
    require(checksum(summary) == checksum(expected), "mixed summary drift")
    intervals = intervals70.compare(report, sources, expected)
    print(json.dumps(intervals, indent=2), file=progress, flush=True)
    check("replay", "wcxb/readers64/compare.py")
    check("go", "wcxb/guides65/go_peer.py", "--reference", folder / "replay.json")
    check("regions", "regions/development.py", "--focus")
    check("efficiency", "regions/efficiency.py", "--focus", "--reference", BENCH / "regions/focus69.json")
    return {"spider": build, "summaries": summaries, "mixed_intervals": intervals}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, help="directory with six new reports from the pinned build")
    parser.add_argument("--build", default=PIN, help="expected Spider SHA-256")
    parser.add_argument("--file", type=Path, default=HERE / "paired.json", help="compact report path")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--markdown", action="store_true", help="write verified comparison tables to stdout")
    output.add_argument("--json", action="store_true", help="write verified summaries and mixed intervals to stdout")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{64}", args.build):
        parser.error("expected a lowercase SHA-256 digest for --build")
    if args.record and args.file.exists():
        parser.error("use a new --file path")
    data = record(args.record, args.build) if args.record else load(args.file)
    with TemporaryDirectory() as tmp:
        result = verify(data, Path(tmp), args.build, progress=sys.stderr if args.json or args.markdown else None)
    if args.record:
        with args.file.open("x", encoding="utf-8") as stream:
            print(json.dumps(data, separators=(",", ":")), file=stream)
    if args.json:
        print(json.dumps(result, allow_nan=False, separators=(",", ":")))
    elif args.markdown:
        from reader_examples.reader_tables import markdown

        print(markdown(result))


if __name__ == "__main__":
    main()
