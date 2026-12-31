"""Freeze, measure or verify the paired publisher Markdown comparison."""

import argparse
import json
import platform
import subprocess
import sys
from collections import Counter
from importlib.metadata import version
from math import fsum
from pathlib import Path
from random import Random
from statistics import mean
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from daniel.audit_sites import COUNTS, LANGUAGES, commitment
from regions import experiment as regions
from webmain.run import digest, engine, f1, require

FROZEN = HERE / "freeze.json"
REVISION = "cf3e2959ffc4fde13e0714d2b6d50c2bd220ed3b"
SOURCE = "2d117b7a911fc732cf8fecad6f3751b966eb0f7ab8932d46673c2decb80df8fd"
PRIOR = {**COUNTS, "daniel": sum(LANGUAGES.values()), "regions": 7809}
RELEASES = {"candidate": "0.37.0", "previous": "0.36.0"}
READERS = (*RELEASES, "trafilatura")
SEED = 3901
DRAWS = 10_000
INPUTS = (
    "manifest.json",
    "PROTOCOL.md",
    "screen.py",
    "test.py",
    "compare.py",
    "test_compare.py",
    "../regions/experiment.py",
    "../regions/screen.py",
    "../daniel/audit_sites.py",
    "../webmain/run.py",
    "../webmain/prospective.py",
    "../webmain/select_pages.py",
    "../wcxb/audit.py",
    "../wcxb/source.py",
    "../unseen/prepare.py",
    "../quality/run.py",
    "../articles/run.py",
    "../snippets/run.py",
    "../readability/run.py",
    "../readability/previous.json",
    "../readability/results.json",
    "../articles/requirements.txt",
)


def sha(value):
    return isinstance(value, str) and regions.SHA.fullmatch(value)


def select():
    data = json.loads((HERE / "manifest.json").read_bytes(), object_pairs_hook=regions.unique)
    for name, field in (("PROTOCOL.md", "protocol"), ("screen.py", "audit")):
        require(digest((HERE / name).read_bytes()) == data[field], f"changed {name}")
    require(data["revision"] == REVISION and data["source"] == SOURCE, "wrong source")
    require(data["prior"] == PRIOR and sum(PRIOR.values()) == 13_884, "wrong prior pool")
    kept, excluded = data["retained"], data["excluded"]
    require(kept and not kept.keys() & excluded.keys(), "contradictory membership")
    require(len(kept) + len(excluded) == 424, "incomplete inventory")
    require(commitment(kept) == data["commitment"], "selection drift")
    require(all(sha(key) for key in kept.keys() | excluded.keys()), "invalid page ID")
    for reasons in excluded.values():
        require(
            isinstance(reasons, list) and reasons and all(isinstance(s, str) and s for s in reasons),
            "missing exclusion reason",
        )
    for row in kept.values():
        require(isinstance(row, list) and len(row) == 6 and all(map(sha, row[:5])), "invalid commitments")
        require(row[1] == row[2], "input differs from raw HTML")
        require(type(row[5]) is int and row[5] >= 36, "invalid reference size")
    for i in (1, 3, 4):
        require(len({row[i] for row in kept.values()}) == len(kept), "repeated input or reference")
    return data


def protocol(data):
    packages = dict(
        line.split("==") for line in (HERE / "../articles/requirements.txt").read_text().splitlines()
    )
    packages.update({"markdown-it-py": "4.0.0", "mdurl": "0.1.2"})
    require(packages["trafilatura"] == "2.4.0", "wrong comparison reader")
    return {
        "files": {name: digest((HERE / name).read_bytes()) for name in INPUTS},
        "membership": data["commitment"],
        "pages": len(data["retained"]),
        "sites": len({row[0] for row in data["retained"].values()}),
        "releases": RELEASES,
        "packages": packages,
        "python": "3.12.14",
        "target": "linux-x86_64",
        "command": ["markdown", "FILE", *regions.FLAGS],
        "peer": "preimport_fork_markdown_no_comments",
        "timeout_seconds": regions.TIMEOUT,
        "primary": "site_mean_word_f1_candidate_minus_trafilatura",
        "seed": SEED,
        "draws": DRAWS,
    }


def check_freeze(plan):
    raw = FROZEN.read_bytes()
    data = json.loads(raw, object_pairs_hook=regions.unique)
    require(
        set(data) == {"protocol", "sha256"} and commitment(data["protocol"]) == commitment(plan),
        "freeze drift",
    )
    hashes = data["sha256"]
    require(hashes.keys() == RELEASES.keys(), "wrong releases")
    for row in hashes.values():
        require(
            set(row) == {"archive", "checksums", "binary"} and all(map(sha, row.values())),
            "invalid release hashes",
        )
    require(len({h["binary"] for h in hashes.values()}) == 2, "same executable twice")
    return raw, hashes


def committed(plan, frozen):
    for name, expected in {FROZEN.name: digest(frozen), **plan["files"]}.items():
        raw = subprocess.check_output(["git", "--no-replace-objects", "show", f"HEAD:./{name}"], cwd=HERE)
        require(digest(raw) == expected, f"commit protocol and freeze before measurement: {name}")


def readers(plan, releases, tmp, frozen=None):
    require(
        sys.platform == "linux"
        and platform.machine() == "x86_64"
        and platform.python_implementation() == "CPython"
        and platform.python_version() == plan["python"],
        "wrong platform or Python",
    )
    for name, pin in plan["packages"].items():
        require(version(name) == pin, f"expected {name}=={pin}")
    paths, hashes = {}, {}
    for key, number in RELEASES.items():
        body, hashes[key] = regions.base.release(releases, number)
        paths[key] = tmp / key
        paths[key].write_bytes(body)
        paths[key].chmod(0o700)
    require(frozen is None or frozen == hashes, "release differs from freeze")
    for name, path in paths.items():
        output = subprocess.check_output([path, "--version"], timeout=10, text=True)
        require(output.strip() == "spider " + RELEASES[name], "wrong CLI version")
    return paths, hashes


def interval(points):
    rng = Random(SEED)
    n = len(points)
    stats = sorted(fsum(rng.choices(points, k=n)) / n for _ in range(DRAWS))
    return [stats[249], stats[9749]]


def contrast(scores, other, cohort):
    delta = {k: v - scores[other][k] for k, v in scores["candidate"].items()}
    points = regions.sites(delta, cohort)
    return {
        "site_difference": mean(points),
        "paired95": interval(points),
        "page_difference": mean(delta.values()),
        "better": sum(d > 0 for d in delta.values()),
        "worse": sum(d < 0 for d in delta.values()),
        "tied": sum(d == 0 for d in delta.values()),
    }


def summarize(rows, cohort):
    require(rows and rows.keys() == cohort.keys(), "missing or extra page")
    for key, page in rows.items():
        require(tuple(page) == READERS, "missing, extra or unordered reader")
        for length, hit, quad, status, output in page.values():
            require(all(type(i) is int and i >= 0 for i in (length, hit, quad)), "bad counts")
            shorter = min(cohort[key][5], length)
            require(
                hit <= shorter and quad <= min(hit, max(0, shorter - 3)) and (not quad or hit >= 4),
                "impossible overlap",
            )
            require(status in regions.STATUSES and sha(output), "invalid status or digest")
            if status == "ok":
                require(output != digest(""), "empty output marked ok")
            else:
                require(length == 0 and output == digest(""), "nonempty failure")
    words, four, scores = {}, {}, {}
    for name in READERS:
        words[name] = {k: f1(row[name], cohort[k][5], 1) for k, row in rows.items()}
        four[name] = {k: f1(row[name], cohort[k][5], 4) for k, row in rows.items()}
        statuses = Counter(row[name][3] for row in rows.values())
        scores[name] = {
            "pages": len(rows),
            "sites": len({row[0] for row in cohort.values()}),
            "statuses": {s: statuses[s] for s in regions.STATUSES},
            "zero_tokens": sum(row[name][0] == 0 for row in rows.values()),
            "page_f1": mean(words[name].values()),
            "page_four": mean(four[name].values()),
            "site_f1": mean(regions.sites(words[name], cohort)),
            "site_four": mean(regions.sites(four[name], cohort)),
        }
    paired = {
        "candidate_minus_" + other: {
            **contrast(words, other, cohort),
            "four": contrast(four, other, cohort),
        }
        for other in ("trafilatura", "previous")
    }
    return {"readers": scores, "paired": paired}


def report(rows, cohort, frozen):
    return {
        "freeze_sha256": digest(frozen),
        "order_sha256": commitment(list(rows)),
        "rows_sha256": commitment(rows),
        "rows": rows,
        "summary": summarize(rows, cohort),
    }


def verify(saved, cohort, frozen):
    expected = report(saved["rows"], cohort, frozen)
    require(commitment(saved) == commitment(expected), "report or freeze drift")


def measure(tmp, paths, source, data, frozen, hashes):
    # Keep selection and verification independent of reader and HTML packages.
    from publishers import screen
    from trafilatura import extract

    md = engine()
    rows = {}
    path = tmp / "page.html"
    for key, html, words in screen.inputs(source, data):
        require(key in data["retained"] and key not in rows, "unknown or repeated input")
        path.write_bytes(html.encode())
        rows[key] = {name: regions.observe(name, paths, extract, path, words, md) for name in READERS}
    for key, path in paths.items():
        require(digest(path.read_bytes()) == hashes[key]["binary"], "reader changed during measurement")
    require(check_freeze(protocol(data))[0] == frozen, "freeze drift")
    return report(rows, data["retained"], frozen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("select", "freeze", "check-freeze"):
        mode.add_argument("--" + flag, action="store_true")
    for flag in ("measure", "verify", "replay"):
        mode.add_argument("--" + flag, type=Path, metavar="REPORT")
    parser.add_argument("--releases", type=Path)
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    if bool(args.releases) != bool(args.freeze or args.measure or args.replay):
        parser.error("provide --releases only for freeze, measurement or replay")
    if bool(args.source) != bool(args.measure or args.replay):
        parser.error("provide --source only for measurement or replay")
    data = select()
    plan = protocol(data)
    if args.select:
        print(plan["pages"], "pages on", plan["sites"], "sites", plan["membership"])
        return
    if args.freeze:
        require(not FROZEN.exists(), "freeze already exists")
        with TemporaryDirectory() as tmp:
            _, hashes = readers(plan, args.releases, Path(tmp))
        regions.base.save(FROZEN, {"protocol": plan, "sha256": hashes})
        return
    frozen, hashes = check_freeze(plan)
    if args.check_freeze:
        print("Verified freeze", digest(frozen))
        return
    if args.verify or args.replay:
        saved = json.loads((args.verify or args.replay).read_bytes(), object_pairs_hook=regions.unique)
        verify(saved, data["retained"], frozen)
        if args.verify:
            print(json.dumps(saved["summary"], indent=2))
            return
    if args.measure:
        require(not args.measure.exists(), "provide a new output file")
    committed(plan, frozen)
    with TemporaryDirectory() as tmp:
        paths, _ = readers(plan, args.releases, Path(tmp), hashes)
        now = measure(Path(tmp), paths, args.source, data, frozen, hashes)
    if args.replay:
        require(now == saved, "reader status, count or output digest changed")
        print("Matched all", plan["pages"], "pages for three readers")
    else:
        regions.base.save(args.measure, now)
        print(json.dumps(now["summary"], indent=2))


if __name__ == "__main__":
    main()
