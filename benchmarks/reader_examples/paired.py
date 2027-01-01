"""Rebuild and verify the combined reader reports from shared rows and fresh observations."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
PRIOR = BENCH / "wcxb/boundaries"
PIN = "76f6be70c9706e969c4a6f110fe13466feca1837fdd3ac2ab22a2f55a78b235c"
sys.path.insert(0, str(BENCH))
from webmain.run import digest, require
from wcxb.mixed_sites import intervals70, next as mixed

REPORTS = ("articles", "mixed", "replay", "go", "efficiency", "regions")


def unique(pairs):
    mapping = dict(pairs)
    require(len(mapping) == len(pairs), "duplicate key")
    return mapping


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def checksum(data):
    return digest(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False))


def prior(name):
    # Reuse a page only when its status, counts and output digest all match.
    if name == "regions":
        data = load(BENCH / "regions/focus69.json")
        data.update(binary_sha256=PIN, version="spider 0.70.0")
    else:
        data = load(PRIOR / (name + ".json"))
        if name == "articles":
            data["identity"]["spider"]["sha256"] = PIN
        elif name == "mixed":
            data["identity"]["binary_sha256"]["after"] = PIN
        elif name == "efficiency":
            data["binary_sha256"] = PIN
        else:
            data["spider"]["sha256"] = PIN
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


def record(folder):
    result = {"spider": PIN}
    for name in REPORTS:
        data = load(folder / (name + ".json"))
        entry = dict(sha256=checksum(data), samples=observations(name, data))
        if name != "regions":
            entry["summary"] = data["summary"]
        result[name] = entry
    return result


def reconstruct(name, entry):
    report = prior(name)
    samples = entry["samples"]
    if name == "mixed":
        for key, group in report["groups"].items():
            group["passes"] = samples[key]
    elif name != "regions":
        for key in observations(name, report):
            report[key] = samples[key]
    if name != "regions":
        report["summary"] = entry["summary"]
    require(samples == observations(name, report), name + " samples changed")
    require(entry["sha256"] == checksum(report), name + " differs from the measured report")
    return report


def verify(data, folder):
    require(data["spider"] == PIN and set(data) == {"spider", *REPORTS}, "wrong build or report set")
    for name in REPORTS:
        path = folder / (name + ".json")
        path.write_text(json.dumps(reconstruct(name, data[name])), encoding="utf-8")
    require(record(folder) == data, "unexpected observations")

    def check(name, script, *args):
        subprocess.run([sys.executable, "-IBS", BENCH / script, "--verify", folder / (name + ".json"),
                        *args], check=True, stdout=subprocess.DEVNULL)
        print("Verified", name, flush=True)

    check("articles", "wcxb/guides65/article_next.py", "--sha256", PIN)
    report = load(folder / "mixed.json")
    summary = report.pop("summary")
    sources = mixed.archive()
    expected = mixed.summarize(report, mixed.identity(PIN, "0.70.0"), sources)
    require(checksum(summary) == checksum(expected), "mixed summary drift")
    print(json.dumps(intervals70.compare(report, sources, expected), indent=2), flush=True)
    check("replay", "wcxb/readers64/compare.py")
    check("go", "wcxb/guides65/go_peer.py", "--reference", folder / "replay.json")
    check("regions", "regions/development.py", "--focus")
    check("efficiency", "regions/efficiency.py", "--focus", "--reference", BENCH / "regions/focus69.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, help="directory with six new reports from the pinned build")
    args = parser.parse_args()
    output = HERE / "paired.json"
    data = record(args.record) if args.record else load(output)
    with TemporaryDirectory() as tmp:
        verify(data, Path(tmp))
    if args.record:
        with output.open("x", encoding="utf-8") as stream:
            print(json.dumps(data, separators=(",", ":")), file=stream)


if __name__ == "__main__":
    main()
