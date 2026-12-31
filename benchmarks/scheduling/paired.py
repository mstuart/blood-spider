"""Compare rolling HTTP on two binaries against fixed windows on the second."""

import argparse
import json
import platform
import re
import subprocess
import sys
from itertools import permutations
from pathlib import Path
from random import Random
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule as s
from schedule import require

CASES = {
    "before": ("before", "rolling"),
    "after": ("after", "rolling"),
    "fixed": ("after", "fixed"),
}
ROUNDS = 12
SEED = 4100
FIELDS = {
    "round", "block", "case", "variant", "binary_sha256", "output_sha256",
    "rows", "requests", "connections", "elapsed_ns", "robots_ns", "index_ns",
    "child_ns", "cpu_us", "rss_kib", "voluntary", "involuntary", "quota_hits",
    "samples", "spans_ns",
}


def plan(profile):
    # Shuffle two complete blocks independently. Each case occupies each
    # position twice per block and precedes each other case equally often.
    rng = Random(SEED + list(s.PROFILES).index(profile))
    choices = list(permutations(CASES))
    for base in range(0, ROUNDS, len(choices)):
        rng.shuffle(choices)
        for i, order in enumerate(choices, base):
            for variant in order:
                yield i, variant


def config():
    settings = s.config()
    del settings["sample_ms"], settings["rescan_ms"]
    settings["sources"].update(s.hashes({"paired": Path(__file__)}))
    settings.update(
        rounds=ROUNDS, seed=SEED, block="plain", depth=1, css="h1", stream=True,
        cases={name: list(pair) for name, pair in CASES.items()},
        profiles={name: list(size) for name, size in s.PROFILES.items()},
    )
    return settings


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def summary(rows):
    groups = {}
    result = {}
    for variant in CASES:
        runs = [r for r in rows if r["variant"] == variant]
        values = [s.metrics(row) for row in runs]
        groups[variant] = values
        result[variant] = {k: round(median(v[k] for v in values), 4) for k in values[0]}
        hits = [row["quota_hits"] for row in runs]
        result[variant]["quota_hits"] = None if None in hits else sum(hits)
    clean = [all(r["quota_hits"] == 0 for r in rows if r["round"] == i) for i in range(ROUNDS)]
    result["rounds_without_quota_events"] = (
        None if any(r["quota_hits"] is None for r in rows) else sum(clean)
    )
    # The caller checks the exact randomized run order, so each filtered
    # list is in round order. Ratios and wins use matched rounds.
    for a, b in [("after", "before"), ("after", "fixed"), ("before", "fixed")]:
        comparison = {}
        for key in ("elapsed_ms", "cpu_ms", "rss_kib", "child_ms", "active_ms", "service_ms"):
            if key not in groups[a][0]:
                continue
            values = [(x[key], y[key]) for x, y in zip(groups[a], groups[b], strict=True)]
            comparison[key] = {
                "ratio": round(median(x / y for x, y in values), 5),
                "lower": sum(x < y for x, y in values),
                "equal": sum(x == y for x, y in values),
            }
        result[f"{a}_over_{b}"] = comparison
    return result


def check_row(profile, row, expected, digests, i, variant):
    build, case = CASES[variant]
    require(set(row) == FIELDS, "trial fields")
    require(row["variant"] == variant and row["binary_sha256"] == digests[build],
            "wrong build or order")
    s.verify_row(row, profile, expected, i, "plain", case)


def verify_group(profile, group, digests):
    require(set(group) == {"origin", "fixture", "rows", "summary"}, "profile fields")
    url = group["origin"]
    require(re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}", url)
            and int(url.rsplit(":", 1)[1]) <= 65535, "loopback only")
    require(group["fixture"] == list(s.fingerprint(*s.PROFILES[profile])), "fixture drift")
    expected = s.reference.expected(url, s.PROFILES[profile][0])[0]
    rows = group["rows"]
    for row, (i, variant) in zip(rows, plan(profile), strict=True):
        check_row(profile, row, expected, digests, i, variant)
    require(canonical(group["summary"]) == canonical(summary(rows)), "summary drift")
    return len(rows)


def verify(report):
    require(set(report) == {"config", "groups", "python", "linux", "machine", "versions", "sha256"},
            "report fields")
    require(canonical(report["config"]) == canonical(config()), "runner or settings changed")
    require(set(report["groups"]) == set(s.PROFILES), "profile coverage")
    require(all(isinstance(report[k], str) and report[k] for k in ("linux", "machine", "python")),
            "runtime")
    digests = report["sha256"]
    versions = report["versions"]
    require(set(digests) == set(versions) == {"before", "after"} and len(set(digests.values())) == 2
            and all(re.fullmatch("[0-9a-f]{64}", h) for h in digests.values())
            and all(re.fullmatch(r"spider \d+\.\d+\.\d+", v) for v in versions.values()),
            "build identities")
    return sum(verify_group(name, data, digests) for name, data in report["groups"].items())


def live(paths, smoke):
    env = s.network.environment()
    digests = s.hashes(paths)
    require(len(set(digests.values())) == 2, "choose two different binaries")
    versions = {
        name: subprocess.check_output([path, "--version"], text=True, timeout=10, env=env).strip()
        for name, path in paths.items()
    }
    report = dict(config=config(), groups={}, python=platform.python_version(), linux=platform.release(),
                  machine=platform.machine(), versions=versions, sha256=digests)
    for profile in ("sparse",) if smoke else s.PROFILES:
        with s.server(profile) as site:
            expected = s.reference.expected(site.url, len(site.pages))[0]
            rows = []
            for i, variant in plan(profile):
                if smoke and i:
                    break
                build, case = CASES[variant]
                row = s.trial(site, profile, i, "plain", case, paths[build], env)
                row.update(variant=variant, binary_sha256=digests[build])
                check_row(profile, row, expected, digests, i, variant)
                rows.append(row)
            if not smoke:
                report["groups"][profile] = dict(origin=site.url, fixture=s.fixture_id(site.pages),
                                                 rows=rows, summary=summary(rows))
    require(s.hashes(paths) == digests, "executable changed")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path)
    mode.add_argument("--run", type=Path)
    mode.add_argument("--smoke", action="store_true")
    parser.add_argument("--before", type=Path)
    parser.add_argument("--after", type=Path)
    args = parser.parse_args()
    if args.verify:
        if args.before or args.after:
            parser.error("verification takes no binaries")
        report = json.loads(args.verify.read_bytes())
    else:
        if sys.platform != "linux" or not args.before or not args.after or (args.run and args.run.exists()):
            parser.error("use Linux with --before, --after and a new report path")
        paths = {"before": args.before.resolve(strict=True), "after": args.after.resolve(strict=True)}
        report = live(paths, args.smoke)
        if args.smoke:
            print("Checked both rolling builds and the fixed control on one sparse round")
            return
    print(f"Verified {verify(report)} crawls")
    if args.run:
        with args.run.open("x") as output:
            output.write(canonical(report) + "\n")
    for profile, group in report["groups"].items():
        print(profile, json.dumps(group["summary"]))


if __name__ == "__main__":
    main()
