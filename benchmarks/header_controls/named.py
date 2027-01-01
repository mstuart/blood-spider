"""Replay the stock tables keyed by visible branch. Reuse lxml observations from results.json."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

if __package__:
    from . import run
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import run

ARCHIVE = Path(__file__).with_name("named52.json")
SCHEMA = dict(rows="tbody tr", key="branch", fields=[
    dict(name="branch", css="th[scope=row]"), run.SCHEMA["fields"][1],
])
TARGET = dict(zip(run.BRANCHES, run.TARGET, strict=True))
POLICIES = {f"{source}.{mode}": (*options, *flags) for source, options in run.SOURCES.items()
            for mode, flags in run.MODES.items()}


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=run.unique)


def unpack(frame):
    results = {}
    for row in frame["rows"]:
        branch, data, status = row["key"], row["data"], row["status"]
        run.require(branch in TARGET and branch not in results, "unexpected or duplicate branch")
        run.require(data["branch"] == branch and status["branch"] == "ok", "unverified branch")
        run.require(row["ok"] is (data["available"] is not None), "inconsistent row status")
        results[branch] = [status["available"], data["available"]]
    run.require(results.keys() == TARGET.keys(), "missing branch")
    run.require(frame["ok"] is all(row["ok"] for row in frame["rows"]), "inconsistent frame status")
    return results


def measure(binary):
    version = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
    build = dict(version=version, sha256=hashlib.sha256(binary.read_bytes()).hexdigest())
    cases = {}
    for layout in run.LAYOUTS:
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "schema.json").write_text(json.dumps(SCHEMA))
            for day in (1, 2):
                (folder / "page.html").write_text(run.page(layout, day))
                subprocess.run([binary, "record", "page.html", "--schema", "schema.json",
                                "--output", f"{day}.json"], cwd=folder, check=True,
                               stdout=subprocess.DEVNULL, timeout=10)
            for a, b in ((1, 2), (2, 1)):
                subprocess.run([binary, "learn", f"{a}.json", f"{b}.json", "--approve",
                                "--output", f"{a}{b}.json"], cwd=folder, check=True,
                               stdout=subprocess.DEVNULL, timeout=10)
            pages = "".join(json.dumps(run.page(layout, 3, c == "swap")) + "\n" for c in run.CHANGES)
            for policy, flags in POLICIES.items():
                proc = subprocess.run([binary, "batch", "extract", *flags], cwd=folder,
                                      input=pages, text=True, stdout=subprocess.PIPE, timeout=10)
                frames = [json.loads(line, object_pairs_hook=run.unique) for line in proc.stdout.splitlines()]
                run.require(proc.returncode == int(any(not f["ok"] for f in frames)), "bad exit status")
                for change, frame in zip(run.CHANGES, frames, strict=True):
                    cases.setdefault(f"{layout}.{change}", {})[policy] = unpack(frame)
    return report_for(build, cases)


def report_for(build, cases):
    reference = read(run.ARCHIVE)
    run.verify(reference)
    run.require(build.keys() == {"version", "sha256"} and build["version"] == "spider 0.52.0" and
                re.fullmatch("[0-9a-f]{64}", build["sha256"]), "invalid build")
    run.require(cases.keys() == reference["cases"].keys(), "wrong cases")
    summary = {p: Counter(verified=0, wrong_ok=0, recovered=0, wrong_recovered=0,
                          withheld=0, candidate=0) for p in POLICIES}
    for name, methods in cases.items():
        layout, change = name.split(".")
        run.require(methods.keys() == POLICIES.keys(), f"{name} wrong policies")
        for policy, observations in methods.items():
            status = "ok"
            if layout.startswith("col") and change == "swap":
                status = "recovered" if policy == "baseline.recover_75" else "drift"
            run.require(observations.keys() == TARGET.keys(), f"{name} wrong branches")
            for branch, target in TARGET.items():
                observed = observations[branch]
                expected = [status, None if status == "drift" else target]
                run.require(observed == expected, f"{name} {policy} {branch} expected {expected}")
                summary[policy][run.score(*observed, target)] += 1
    for peer in run.PEERS:
        summary[peer] = reference["summary"][peer]
    return dict(build=build, schema=SCHEMA, expected=TARGET, reference="results.json",
                reference_fixtures_sha256=reference["fixtures_sha256"], cases=cases, summary=summary)


def verify(report):
    expected = report_for(report["build"], report["cases"])
    run.require(json.dumps(report, sort_keys=True) == json.dumps(expected, sort_keys=True),
                "changed metadata or summary")
    return expected["summary"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--spider", type=Path)
    group.add_argument("--verify", nargs="?", const=ARCHIVE, type=Path, metavar="REPORT")
    args = parser.parse_args()
    result = verify(read(args.verify)) if args.verify else measure(args.spider.resolve(strict=True))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
