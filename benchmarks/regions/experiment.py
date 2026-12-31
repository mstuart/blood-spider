"""Freeze a paired reader comparison, measure it once, or verify the report."""

import argparse
import json
import multiprocessing
import os
import platform
import re
import subprocess
import sys
from collections import Counter, defaultdict
from importlib.metadata import version
from math import fsum
from pathlib import Path
from random import Random
from statistics import mean
from tempfile import TemporaryDirectory, TemporaryFile
from time import monotonic

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from daniel.audit_sites import commitment
from webmain import prospective as base
from webmain.run import counts, digest, engine, f1, require

FROZEN = HERE / "freeze.json"
RELEASES = {"candidate": "0.33.0", "previous": "0.32.0"}
READERS = (*RELEASES, "trafilatura")
STATUSES = ("ok", "empty", "error", "timeout")
FLAGS = ["--main", "--large-file"]
TIMEOUT = 30
SEED = 3801
DRAWS = 10_000
SHA = re.compile("[0-9a-f]{64}")
INPUTS = (
    "manifest.json",
    "PROTOCOL.md",
    "screen.py",
    "test.py",
    "experiment.py",
    "test_experiment.py",
    "EXPERIMENT.md",
    "../daniel/audit_sites.py",
    "../webmain/run.py",
    "../webmain/select_pages.py",
    "../wcxb/audit.py",
    "../wcxb/source.py",
    "../unseen/prepare.py",
    "../webmain/prospective.py",
    "../articles/requirements.txt",
)
CORPUS = "85765fe798f07c14eb1c92945046eaa56e0da59663f70b9c498647d7dfd78884"


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs), "duplicate JSON key")
    return data


def select():
    raw = (HERE / "manifest.json").read_bytes()
    data = json.loads(raw, object_pairs_hook=unique)
    for name, field in (("PROTOCOL.md", "protocol"), ("screen.py", "audit")):
        require(digest((HERE / name).read_bytes()) == data[field], f"changed {name}")
    require(data["source"] == CORPUS and sum(data["prior"].values()) == 6075, "wrong sources")
    kept, excluded = data["retained"], data["excluded"]
    require(kept and not kept.keys() & excluded.keys(), "contradictory membership")
    require(len(kept) + len(excluded) == 7809, "incomplete inventory")
    require(commitment(kept) == data["commitment"], "selection drift")
    require(all(SHA.fullmatch(key) for key in kept.keys() | excluded.keys()), "invalid page ID")
    for row in kept.values():
        require(len(row) == 9 and all(SHA.fullmatch(v) for v in row[:5]), "invalid commitments")
        require(type(row[5]) is int and row[5] >= 36, "bad region size")
        require(all(isinstance(v, str) and v for v in row[6:]), "bad metadata")
    for i in (1, 2, 4):
        require(len({v[i] for v in kept.values()}) == len(kept), "repeated input or reference")
    return data


def protocol(data):
    packages = dict(
        line.split("==") for line in (HERE / "../articles/requirements.txt").read_text().splitlines()
    )
    packages.update({"markdown-it-py": "4.0.0", "mdurl": "0.1.2"})
    return {
        "files": {name: digest((HERE / name).read_bytes()) for name in INPUTS},
        "membership": data["commitment"],
        "pages": len(data["retained"]),
        "sites": len({row[0] for row in data["retained"].values()}),
        "releases": RELEASES,
        "packages": packages,
        "python": "3.12.14",
        "target": "linux-x86_64",
        "command": ["markdown", "FILE", *FLAGS],
        "peer": "preimport_fork_markdown_no_comments",
        "timeout_seconds": TIMEOUT,
        "primary": "site_mean_word_f1_candidate_minus_trafilatura",
        "seed": SEED,
        "draws": DRAWS,
    }


def check_freeze(plan):
    raw = FROZEN.read_bytes()
    data = json.loads(raw, object_pairs_hook=unique)
    require(set(data) == {"protocol", "sha256"} and data["protocol"] == plan, "freeze drift")
    hashes = data["sha256"]
    require(hashes.keys() == RELEASES.keys(), "wrong releases")
    for row in hashes.values():
        require(
            set(row) == {"archive", "checksums", "binary"} and all(SHA.fullmatch(v) for v in row.values()),
            "invalid release hashes",
        )
    require(len({h["binary"] for h in hashes.values()}) == 2, "same executable twice")
    return raw, hashes


def committed(plan, frozen):
    for name, sha in {FROZEN.name: digest(frozen), **plan["files"]}.items():
        raw = subprocess.check_output(["git", "--no-replace-objects", "show", f"HEAD:./{name}"], cwd=HERE)
        require(digest(raw) == sha, f"commit protocol and freeze before measurement: {name}")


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
        body, hashes[key] = base.release(releases, number)
        paths[key] = tmp / key
        paths[key].write_bytes(body)
        paths[key].chmod(0o700)
    require(frozen is None or frozen == hashes, "release differs from freeze")
    for name, path in paths.items():
        output = subprocess.check_output([path, "--version"], timeout=10, text=True)
        require(output.strip() == "spider " + RELEASES[name], "wrong CLI version")
    return paths, hashes


def inputs(path, data):
    import screen

    remaining = set(data["retained"]) | set(data["excluded"])
    for key, page in screen.pages(path):
        require(key in remaining, "unknown or repeated source ID")
        remaining.remove(key)
        if key not in data["retained"]:
            continue
        row = data["retained"][key]
        source = screen.scrub(screen.parse(page["html"]))
        words = screen.gold(page["main_html"])
        actual = [
            digest(page["html"]),
            digest(source),
            digest(page["main_html"]),
            commitment(words),
            len(words),
        ]
        require(actual == row[1:6], "input or reference drift")
        yield key, source, words
    require(not remaining, "missing source IDs")


def child(extract, path, output):
    # Keep diagnostics and page contents out of the measurement log.
    with open(os.devnull, "wb") as null:
        os.dup2(null.fileno(), 1)
        os.dup2(null.fileno(), 2)
    result = extract(path.read_bytes().decode(), output_format="markdown", include_comments=False)
    output.write((result or "").encode())
    output.flush()


def peer(extract, path):
    # A file avoids filling a pipe while the parent waits for the process to exit.
    with TemporaryFile() as output:
        proc = multiprocessing.get_context("fork").Process(target=child, args=(extract, path, output))
        deadline = monotonic() + TIMEOUT
        proc.start()
        try:
            proc.join(max(0, deadline - monotonic()))
            if proc.exitcode is None:
                raise subprocess.TimeoutExpired("trafilatura", TIMEOUT)
            if proc.exitcode:
                raise subprocess.CalledProcessError(proc.exitcode, "trafilatura")
            output.seek(0)
            return output.read().decode()
        finally:
            if proc.is_alive():
                proc.kill()
            proc.join()
            proc.close()


def observe(name, paths, extract, path, words, md):
    try:
        if name == "trafilatura":
            result = peer(extract, path)
        else:
            proc = subprocess.run(
                [paths[name], "markdown", path, *FLAGS], capture_output=True, timeout=TIMEOUT, check=False
            )
            if proc.returncode:
                blank = proc.returncode == 1 and not proc.stdout.strip()
                return counts(words, "", "empty" if blank else "error")
            result = proc.stdout.decode()
        return counts(words, result, "ok", md) if result.strip() else counts(words, "", "empty")
    except subprocess.TimeoutExpired:
        return counts(words, "", "timeout")
    except Exception:  # noqa: BLE001 - preserve the whole cohort on reader or projection errors
        return counts(words, "", "error")


def sites(values, cohort):
    groups = defaultdict(list)
    for key, value in values.items():
        groups[cohort[key][0]].append(value)
    return [mean(groups[k]) for k in sorted(groups)]


def interval(points):
    rng = Random(SEED)
    n = len(points)
    stats = sorted(fsum(rng.choices(points, k=n)) / n for _ in range(DRAWS))
    return [stats[249], stats[9749]]


def summarize(rows, cohort):
    require(rows.keys() == cohort.keys(), "missing or extra page")
    groups = {field: defaultdict(list) for field in ("language", "style", "level")}
    for key, page in rows.items():
        require(tuple(page) == READERS, "missing, extra or unordered reader")
        for i, values in enumerate(groups.values(), 6):
            values[cohort[key][i]].append(key)
        for length, hit, quad, status, sha in page.values():
            require(all(type(i) is int and i >= 0 for i in (length, hit, quad)), "bad counts")
            shorter = min(cohort[key][5], length)
            require(
                hit <= shorter and quad <= min(hit, max(0, shorter - 3)) and (not quad or hit >= 4),
                "impossible overlap",
            )
            require(status in STATUSES and SHA.fullmatch(sha), "invalid status or digest")
            if status == "ok":
                require(sha != digest(""), "empty output marked ok")
            else:
                require(length == 0 and sha == digest(""), "nonempty failure")
    words, scores = {}, {}
    for name in READERS:
        words[name] = {k: f1(row[name], cohort[k][5], 1) for k, row in rows.items()}
        four = {k: f1(row[name], cohort[k][5], 4) for k, row in rows.items()}

        def describe(keys, name=name, four=four):
            statuses = Counter(rows[k][name][3] for k in keys)
            return {
                "pages": len(keys),
                "sites": len({cohort[k][0] for k in keys}),
                "statuses": {s: statuses[s] for s in STATUSES},
                "zero_tokens": sum(rows[k][name][0] == 0 for k in keys),
                "page_f1": mean(words[name][k] for k in keys),
                "page_four": mean(four[k] for k in keys),
            }

        scores[name] = {
            **describe(rows),
            "site_f1": mean(sites(words[name], cohort)),
            "site_four": mean(sites(four, cohort)),
            **{
                field: {k: describe(keys) for k, keys in sorted(values.items())}
                for field, values in groups.items()
            },
        }
    paired = {}
    for other in ("trafilatura", "previous"):
        delta = {k: words["candidate"][k] - words[other][k] for k in rows}
        points = sites(delta, cohort)
        paired["candidate_minus_" + other] = {
            "site_difference": mean(points),
            "paired95": interval(points),
            "page_difference": mean(delta.values()),
            "better": sum(d > 0 for d in delta.values()),
            "worse": sum(d < 0 for d in delta.values()),
            "tied": sum(d == 0 for d in delta.values()),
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
    require(saved == report(saved["rows"], cohort, frozen), "report or freeze drift")


def measure(tmp, paths, full, data, frozen, hashes):
    from trafilatura import extract

    md = engine()
    rows = {}
    path = tmp / "page.html"
    for key, source, words in inputs(full, data):
        path.write_bytes(source.encode())
        rows[key] = {name: observe(name, paths, extract, path, words, md) for name in READERS}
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
    parser.add_argument("--full", type=Path)
    args = parser.parse_args()
    if bool(args.releases) != bool(args.freeze or args.measure or args.replay):
        parser.error("provide --releases only for freeze, measurement or replay")
    if bool(args.full) != bool(args.measure or args.replay):
        parser.error("provide --full only for measurement or replay")
    data = select()
    plan = protocol(data)
    if args.select:
        print(plan["pages"], "pages on", plan["sites"], "sites", plan["membership"])
        return
    if args.freeze:
        require(not FROZEN.exists(), "freeze already exists")
        with TemporaryDirectory() as tmp:
            _, hashes = readers(plan, args.releases, Path(tmp))
        base.save(FROZEN, {"protocol": plan, "sha256": hashes})
        return
    frozen, hashes = check_freeze(plan)
    if args.check_freeze:
        print("Verified freeze", digest(frozen))
        return
    if args.verify or args.replay:
        saved = json.loads((args.verify or args.replay).read_bytes(), object_pairs_hook=unique)
        verify(saved, data["retained"], frozen)
        if args.verify:
            print(json.dumps(saved["summary"], indent=2))
            return
    if args.measure:
        require(not args.measure.exists(), "provide a new output file")
    committed(plan, frozen)
    with TemporaryDirectory() as tmp:
        paths, _ = readers(plan, args.releases, Path(tmp), hashes)
        now = measure(Path(tmp), paths, args.full, data, frozen, hashes)
    if args.replay:
        require(now == saved, "reader status, count or output digest changed")
        print("Matched all", plan["pages"], "pages for three readers")
    else:
        base.save(args.measure, now)
        print(json.dumps(now["summary"], indent=2))


if __name__ == "__main__":
    main()
