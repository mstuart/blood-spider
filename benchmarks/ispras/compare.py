"""Freeze, run or verify the offline Russian news body comparison."""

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
from daniel.audit_sites import commitment
from publishers import compare as publishers
from regions import experiment as regions
from webmain.run import counts, digest, engine, f1, require

FROZEN = HERE / "freeze.json"
REVISION = "fc8a98ffe2454bfcb8c58e44cfce69f4132cd39c"
SOURCE = "2885afa56b8bcf9c88809f7c19e484d8160c96aa4c65cfa48e972b08b2bb8c6a"
PRIOR = {**publishers.PRIOR, "publishers": 424}
COUNT = 722
COLUMNS = ["site_sha256", "raw_sha256", "input_sha256", "text_sha256", "words_sha256", "tokens", "bytes"]
INPUTS = (
    *publishers.INPUTS,
    "CLARIFICATIONS.md",
    "EXPERIMENT.md",
    "../publishers/screen.py",
    "../publishers/compare.py",
)
RELEASES = {"candidate": "0.39.0", "previous": "0.38.0"}
COMMANDS = {
    "candidate_text": ["prose", "INPUT", "--large-file"],
    "previous_text": ["article", "INPUT", "--large-file", "--text"],
    "candidate_md": ["prose", "INPUT", "--large-file", "--markdown"],
}
PEERS = {
    "trafilatura_text": {"output_format": "txt", "include_comments": False},
    "trafilatura_md": {"output_format": "markdown", "include_comments": False},
}
READERS = ("candidate_text", "trafilatura_text", "previous_text", "candidate_md", "trafilatura_md")
PAIRS = (
    ("candidate_text", "trafilatura_text"),
    ("candidate_text", "previous_text"),
    ("previous_text", "trafilatura_text"),
    ("candidate_md", "trafilatura_md"),
)
LIMIT = 4 * 1024**2
STATUSES = (*regions.STATUSES, "size_rejection")
SEED = 4101
DRAWS = 10_000


def load(raw):
    return json.loads(raw, object_pairs_hook=regions.unique)


def select():
    data = load((HERE / "manifest.json").read_bytes())
    for name, field in (("PROTOCOL.md", "protocol"), ("screen.py", "audit")):
        require(digest((HERE / name).read_bytes()) == data[field], f"changed {name}")
    require(data["revision"] == REVISION and data["source"] == SOURCE, "wrong source")
    require(data["prior"] == PRIOR and sum(PRIOR.values()) == 14_308, "wrong prior pool")
    require(data["columns"] == COLUMNS, "wrong manifest columns")
    kept, excluded = data["retained"], data["excluded"]
    ids = [digest(f"ispras/{i}") for i in range(COUNT)]
    require(not kept.keys() & excluded.keys(), "contradictory membership")
    require(kept.keys() | excluded.keys() == set(ids), "incomplete inventory")
    require(commitment(kept) == data["commitment"], "selection drift")
    order = [key for key in ids if key in kept]
    require(commitment(order) == data["order"], "wrong source order")
    for reasons in excluded.values():
        require(
            isinstance(reasons, list) and reasons and all(isinstance(s, str) and s for s in reasons),
            "missing exclusion reason",
        )
    for row in kept.values():
        require(isinstance(row, list) and len(row) == 7 and all(map(publishers.sha, row[:5])), "bad row")
        require(row[1] == row[2], "input differs from raw HTML")
        require(type(row[5]) is int and row[5] >= 36, "invalid reference size")
        require(type(row[6]) is int and row[6] > 0, "invalid input size")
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
        "order": data["order"],
        "pages": len(data["retained"]),
        "sites": len({row[0] for row in data["retained"].values()}),
        "over_limit": sum(row[6] > LIMIT for row in data["retained"].values()),
        "releases": RELEASES,
        "packages": packages,
        "python": "3.12.14",
        "target": "linux-x86_64",
        "commands": COMMANDS,
        "trafilatura": PEERS,
        "reader_order": list(READERS),
        "timeout_seconds": regions.TIMEOUT,
        "primary": "site_mean_word_f1_candidate_text_minus_trafilatura_text",
        "bootstrap_order": "ascending_site_mean_difference",
        "seed": SEED,
        "draws": DRAWS,
    }


def check_freeze(plan):
    raw = FROZEN.read_bytes()
    data = load(raw)
    require(
        set(data) == {"protocol", "sha256"} and commitment(data["protocol"]) == commitment(plan),
        "freeze drift",
    )
    hashes = data["sha256"]
    require(hashes.keys() == RELEASES.keys(), "wrong releases")
    for row in hashes.values():
        require(
            set(row) == {"archive", "checksums", "binary"} and all(map(publishers.sha, row.values())),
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


def observe(name, paths, extract, path, words, md):
    try:
        if name in PEERS:
            # Reuse the isolated child and timeout, overriding its Markdown defaults.
            def configured(source, **_):
                return extract(source, **PEERS[name])

            output = regions.peer(configured, path)
        else:
            binary = paths[name.split("_")[0]]
            command = [path if arg == "INPUT" else arg for arg in COMMANDS[name]]
            proc = subprocess.run([binary, *command], capture_output=True, timeout=regions.TIMEOUT)
            if proc.returncode:
                if path.stat().st_size > LIMIT and b"at most 4194304 bytes" in proc.stderr:
                    return counts(words, "", "size_rejection")
                blank = proc.returncode == 1 and not proc.stdout.strip()
                return counts(words, "", "empty" if blank else "error")
            output = proc.stdout.decode()
        if not output.strip():
            return counts(words, "", "empty")
        return counts(words, output, "ok", md if name.endswith("_md") else None)
    except subprocess.TimeoutExpired:
        return counts(words, "", "timeout")
    except Exception:  # noqa: BLE001 - reader and projection errors score zero
        return counts(words, "", "error")


def interval(points):
    points = sorted(points)
    rng = Random(SEED)
    n = len(points)
    stats = sorted(fsum(rng.choices(points, k=n)) / n for _ in range(DRAWS))
    return [stats[249], stats[9749]]


def outcomes(values):
    return {
        "better": sum(d > 0 for d in values),
        "worse": sum(d < 0 for d in values),
        "tied": sum(d == 0 for d in values),
    }


def contrast(left, right, cohort):
    delta = {k: value - right[k] for k, value in left.items()}
    points = regions.sites(delta, cohort)
    return {
        "site_difference": mean(points),
        "paired95": interval(points),
        "page_difference": mean(delta.values()),
        **outcomes(delta.values()),
        "sites": outcomes(points),
    }


def summarize(rows, cohort):
    require(rows and rows.keys() == cohort.keys(), "missing or extra page")
    for key, page in rows.items():
        require(tuple(page) == READERS, "missing, extra or unordered reader")
        for name, record in page.items():
            require(isinstance(record, list) and len(record) == 5, "bad observation")
            length, hit, quad, status, output = record
            require(all(type(i) is int and i >= 0 for i in (length, hit, quad)), "bad counts")
            shorter = min(cohort[key][5], length)
            require(
                hit <= shorter and quad <= min(hit, max(0, shorter - 3)) and (not quad or hit >= 4),
                "impossible overlap",
            )
            require(status in STATUSES and publishers.sha(output), "invalid status or digest")
            oversized = name in COMMANDS and cohort[key][6] > LIMIT
            if status == "size_rejection":
                require(oversized, "invalid size rejection")
            if oversized:
                require(status in ("size_rejection", "error", "timeout"), "oversized input accepted")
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
            "statuses": {s: statuses[s] for s in STATUSES},
            "zero_tokens": sum(row[name][0] == 0 for row in rows.values()),
            "page_f1": mean(words[name].values()),
            "page_four": mean(four[name].values()),
            "site_f1": mean(regions.sites(words[name], cohort)),
            "site_four": mean(regions.sites(four[name], cohort)),
        }
    paired = {
        left + "_minus_" + right: {
            **contrast(words[left], words[right], cohort),
            "four": contrast(four[left], four[right], cohort),
        }
        for left, right in PAIRS
    }
    return {"readers": scores, "paired": paired}


def report(rows, data, frozen):
    require(commitment(list(rows)) == data["order"], "wrong page order")
    return {
        "freeze_sha256": digest(frozen),
        "order_sha256": data["order"],
        "rows_sha256": commitment(rows),
        "rows": rows,
        "summary": summarize(rows, data["retained"]),
    }


def verify(saved, data, frozen):
    expected = report(saved["rows"], data, frozen)
    require(commitment(saved) == commitment(expected), "report or freeze drift")


def measure(tmp, paths, source, data, frozen, hashes):
    # Keep selection and verification independent of reader and HTML packages.
    from ispras import screen
    from trafilatura import extract

    md = engine()
    rows = {}
    path = tmp / "page.html"
    for key, html, words in screen.inputs(source, data):
        require(key in data["retained"] and key not in rows, "unknown or repeated input")
        path.write_bytes(html.encode())
        rows[key] = {name: observe(name, paths, extract, path, words, md) for name in READERS}
    for key, path in paths.items():
        require(digest(path.read_bytes()) == hashes[key]["binary"], "reader changed during measurement")
    require(check_freeze(protocol(data))[0] == frozen, "freeze drift")
    return report(rows, data, frozen)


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
    require(plan["sites"], "no eligible sites")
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
        saved = load((args.verify or args.replay).read_bytes())
        verify(saved, data, frozen)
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
        print("Matched all", plan["pages"], "pages for five readers")
    else:
        regions.base.save(args.measure, now)
        print(json.dumps(now["summary"], indent=2))


if __name__ == "__main__":
    main()
