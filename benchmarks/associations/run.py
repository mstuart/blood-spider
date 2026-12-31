"""Score field identity on local grouped tables and multi-part accessible names."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "results.json"
sys.path.insert(0, str(HERE))
from fixtures import ROUTES, SCHEMAS, aria, fixtures, keyed, table

MODES = {"strict": (), "recover": ("--recover-at", "75")}
BUILDS = ("old", "current")
METHODS = [f"{build}.{mode}" for build in BUILDS for mode in MODES] + ["keyed"]


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def unique(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fixture_digest():
    corpus = [SCHEMAS, table(), aria(), list(fixtures())]
    return digest(json.dumps(corpus, sort_keys=True).encode())


def extract(binary, directory, *args):
    proc = subprocess.run([binary, *args], cwd=directory, capture_output=True, timeout=15)
    check(proc.returncode in (0, 1), f"{args}: {proc.stderr.decode()}")
    return proc


def values(proc, kind, name):
    rows = json.loads(proc.stdout, object_pairs_hook=unique)
    check(len(rows) == len(ROUTES), f"{name} lost or added rows")
    indexed = {row["key"]: row["data"] for row in rows}
    check(set(indexed) == set(ROUTES), f"{name} wrong row keys")
    fields = SCHEMAS[kind]["fields"]
    result = []
    for route in ROUTES:
        data = indexed[route]
        check(data["route"] == route, f"{name} changed route identity")
        result.extend(data[f["name"]] for f in fields[1:])
    check(proc.returncode == int(None in result), f"{name} inconsistent exit status")
    return result


def reader(binary, recorder=None):
    recorder = recorder or binary
    output = {}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        source = path / "page.html"
        for kind, original in (("table", table()), ("aria", aria())):
            source.write_text(original[0], encoding="utf-8")
            (path / "schema.json").write_text(json.dumps(SCHEMAS[kind]), encoding="utf-8")
            record = extract(recorder, path, "record", source, "--schema", "schema.json", "--output", "saved.json")
            check(record.returncode == 0, f"failed to record {kind} with {recorder}")
            for family, name, (html, _) in fixtures():
                if family != kind:
                    continue
                source.write_text(html, encoding="utf-8")
                case = f"{kind}/{name}"
                output[case] = {}
                for mode, flags in MODES.items():
                    proc = extract(binary, path, "extract", source, "--baseline", "saved.json", *flags)
                    output[case][mode] = values(proc, kind, case)
    return output


def score(actual, expected):
    counts = dict(correct=0, wrong=0, wrong_unavailable=0, withheld=0, withheld_valid=0)
    for value, target in zip(actual, expected, strict=True):
        check(value is None or type(value) is int, "noninteger publication")
        if value is None:
            counts["withheld"] += 1
            counts["withheld_valid"] += int(target is not None)
        elif value == target:
            counts["correct"] += 1
        else:
            counts["wrong"] += 1
            counts["wrong_unavailable"] += int(target is None)
    return counts


def summarize(cases, methods=METHODS):
    return {
        method: score([v for row in cases.values() for v in row[method]],
                      [v for row in cases.values() for v in row["expected"]])
        for method in methods
    }


def measure(binaries):
    builds, outputs = {}, {}
    for name, path in binaries.items():
        binary = path.resolve(strict=True)
        version = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
        builds[name] = dict(version=version, sha256=digest(binary.read_bytes()))
        outputs[name] = reader(binary)
    # Check upgrades against the old snapshot, including its saved expected
    # values and fingerprints, without touching the user's original file.
    upgraded = reader(binaries["current"].resolve(), binaries["old"].resolve())
    check(upgraded == outputs["current"], "upgrading 0.14 snapshots changed the field outputs")
    cases = {}
    for kind, name, (html, expected) in fixtures():
        case = f"{kind}/{name}"
        row = dict(expected=expected, keyed=keyed(kind, html))
        for build in BUILDS:
            for mode in MODES:
                row[f"{build}.{mode}"] = outputs[build][case][mode]
        cases[case] = row
    return dict(fixtures_sha256=fixture_digest(), builds=builds, summary=summarize(cases), cases=cases)


def verify(report):
    check(report["fixtures_sha256"] == fixture_digest(), "changed fixtures, answer key or schema")
    builds = report["builds"]
    check(set(builds) == set(BUILDS), "expected two builds")
    for info in builds.values():
        check(re.fullmatch("[0-9a-f]{64}", info["sha256"]), "invalid SHA-256")
        check(re.fullmatch(r"spider \d+\.\d+\.\d+", info["version"]), "invalid Spider version")
    check(builds["old"]["version"] == "spider 0.14.0", "expected 0.14.0 baseline")
    check(builds["old"]["sha256"] != builds["current"]["sha256"], "identical binaries")
    cases = report["cases"]
    check(set(cases) == {f"{k}/{n}" for k, n, _ in fixtures()}, "unexpected or missing case")
    for kind, name, (html, expected) in fixtures():
        key = f"{kind}/{name}"
        row = cases[key]
        check(set(row) == {"expected", *METHODS}, f"{key} missing or unknown methods")
        check(row["expected"] == expected == keyed(kind, html) == row["keyed"], f"{key} answer mismatch")
        for method in METHODS:
            check(isinstance(row[method], list) and len(row[method]) == len(expected), f"{key} invalid width")
            if name in ("stable", "new-value", "same-ids-0"):
                check(row[method] == expected, f"{key} failed the value control")
    summary = summarize(cases)
    check(report["summary"] == summary, "summary differs from recorded publications")
    for counts in report["summary"].values():
        check(all(type(value) is int for value in counts.values()), "invalid summary count")
    return summary


def check_candidate(binary, report):
    archived = verify(report)
    output = reader(binary.resolve(strict=True))
    methods = [f"current.{mode}" for mode in MODES]
    cases = {}
    changed = []
    for name, row in report["cases"].items():
        cases[name] = dict(expected=row["expected"])
        for mode in MODES:
            method = f"current.{mode}"
            values = output[name][mode]
            cases[name][method] = values
            if values != row[method]:
                changed.append(f"{name} ({mode})")
    actual = summarize(cases, methods)
    expected = {method: archived[method] for method in methods}
    check(actual == expected and not changed,
          f"Changed candidate outputs: {', '.join(changed)}. Expected {expected}, got {actual}")
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--spider", type=Path)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE)
    actions.add_argument("--check", type=Path, metavar="BINARY",
                         help="compare one executable's strict and recovery outputs with the archive")
    args = parser.parse_args()
    try:
        if args.verify or args.check:
            if args.baseline or args.spider:
                parser.error("--baseline and --spider cannot be combined with --verify or --check")
            report = json.loads((args.verify or ARCHIVE).read_text(encoding="utf-8"), object_pairs_hook=unique)
            summary = check_candidate(args.check, report) if args.check else verify(report)
            print(json.dumps(summary, indent=2))
        else:
            if not args.baseline or not args.spider:
                parser.error("use --baseline and --spider together, --verify or --check")
            report = measure(dict(old=args.baseline, current=args.spider))
            verify(report)
            print(json.dumps(report, indent=2))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Association benchmark failed. {error}\n")


if __name__ == "__main__":
    main()
