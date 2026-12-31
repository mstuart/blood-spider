"""Freeze the DAnIEL comparison, measure the full cohort once, or verify a report."""

import argparse
import json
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
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify as selection
from audit_sites import digest, require
from verify import audit
from webmain import prospective as base
from webmain.run import counts, f1

FROZEN = HERE / "freeze.json"
RELEASES = {"candidate": "0.28.0", "previous": "0.27.0"}
PYTHON = "3.12.14"
FLAGS = ["--text", "--large-file"]
READERS = (*RELEASES, "trafilatura")
STATUSES = ("ok", "empty", "error", "timeout")
SEED, DRAWS, TIMEOUT = 3201, 10000, 30
RESERVE = "8d56f17025f1c52074aeb1008b9738232bf414a2a33cdb9adb65f382299a2fa2"
PINS = {
    "manifest.json": selection.PIN,
    "SELECTION.md": audit.PLAN,
    "PROPOSAL.md": "d1f0d234c28d5087104ba42dbd228c950e08c6dabe33cb24177ef1cf142b8ae3",
    "audit_sites.py": "e0d2307b77e9cd68bf352aab06660bddc9f62202819703302187f5913abb43b3",
    "verify.py": "dee90d5b4ab85834df3555dc7565ab2a03d6f9672d6085c08f96a0b60598bc2e",
    "test.py": "f6412477e1552147e8027738d11648456148c4522614f4ae2004b5975089b353",
    "../webmain/run.py": "4d8843e66505a9d394195b28c53e27deb5124400874b1273259ebc03359866e4",
    "../webmain/prospective.py": "ced077c0075c7b5895055be4f4ac18378e29803f92a41ba69d7cb40020adf4b8",
    "../articles/requirements.txt": "054b594fae5b12cf86fbcba4d70a3c21fbc69f2783f5c19a2b4ba261434a8c02",
}
SOURCES = ("EXPERIMENT.md", "experiment.py", "test_experiment.py")
WORKER = """import sys
from pathlib import Path
from trafilatura import extract
html = Path(sys.argv[1]).read_bytes().decode("utf-8")
text = extract(html, output_format="txt", include_comments=False)
sys.stdout.buffer.write((text or "").encode("utf-8"))
"""


def select():
    for name, sha in PINS.items():
        require(digest((HERE / name).read_bytes()) == sha, f"prior file changed: {name}")
    data = json.loads((HERE / "manifest.json").read_bytes())
    selection.verify(data)
    cohort = data["retained"]
    require(data["commitment"] == RESERVE, "cohort changed")
    require(
        len(cohort) == 1171 and len({v[1] for v in cohort.values()}) == 385,
        "wrong cohort",
    )
    return data


def protocol():
    packages = dict(
        line.split("==") for line in (HERE / "../articles/requirements.txt").read_text().splitlines()
    )
    return {
        "files": {
            **PINS,
            **{name: digest((HERE / name).read_bytes()) for name in SOURCES},
        },
        "cohort": RESERVE,
        "pages": 1171,
        "sites": 385,
        "versions": RELEASES,
        "article_flags": FLAGS,
        "python": PYTHON,
        "implementation": "CPython",
        "packages": packages,
        "target": "linux-x86_64",
        "timeout_seconds": TIMEOUT,
        "primary": "site_mean_word_f1_candidate_minus_trafilatura",
        "bootstrap_seed": SEED,
        "bootstrap_draws": DRAWS,
    }


def unique(pairs):
    # Reject duplicate page IDs, statuses or counts hidden by the JSON decoder.
    data = dict(pairs)
    require(len(data) == len(pairs), "duplicate key")
    return data


def freeze_bytes():
    raw = FROZEN.read_bytes()
    data = json.loads(raw, object_pairs_hook=unique)
    require(
        set(data) == {"protocol", "sha256"} and data["protocol"] == protocol(),
        "protocol changed",
    )
    hashes = data["sha256"]
    require(hashes.keys() == RELEASES.keys(), "wrong releases")
    for row in hashes.values():
        require(
            set(row) == {"archive", "binary", "checksums"}
            and all(re.fullmatch(r"[0-9a-f]{64}", sha) for sha in row.values()),
            "invalid release hashes",
        )
    require(len({r["binary"] for r in hashes.values()}) == 2, "same executable twice")
    return raw, hashes


def committed(frozen):
    for name, sha in {FROZEN.name: digest(frozen), **protocol()["files"]}.items():
        raw = subprocess.check_output(["git", "--no-replace-objects", "show", f"HEAD:./{name}"], cwd=HERE)
        require(digest(raw) == sha, f"commit the protocol before measurement: {name}")


def environment():
    require(
        platform.python_implementation() == "CPython"
        and platform.python_version() == PYTHON
        and sys.platform == "linux"
        and platform.machine() == "x86_64",
        f"use Linux x86-64 and Python {PYTHON}",
    )
    for package, pin in protocol()["packages"].items():
        require(version(package) == pin, f"expected {package}=={pin}")
    from trafilatura import extract

    require(callable(extract), "missing Trafilatura extractor")


def readers(folder, tmp, frozen=None):
    environment()
    paths, hashes = {}, {}
    for key, number in RELEASES.items():
        body, hashes[key] = base.release(folder, number)
        paths[key] = tmp / key
        paths[key].write_bytes(body)
        paths[key].chmod(0o700)
    require(frozen is None or hashes == frozen, "release differs from freeze")
    for key, path in paths.items():
        output = subprocess.check_output([path, "--version"], timeout=10, text=True)
        require(output.strip() == "spider " + RELEASES[key], "wrong CLI version")
    return paths, hashes


def load_pages(archive, data):
    cohort = data["retained"]
    remaining = set(cohort) | set(data["excluded"])
    pages = {}
    for name, language, raw, label in audit.source(archive):
        key = digest(name)
        require(key in remaining, "duplicate or unknown input")
        remaining.remove(key)
        if key in cohort:
            lang, _, body, ref, size = cohort[key]
            require(
                (lang, body, ref) == (language, digest(raw), digest(label)),
                "raw page drift",
            )
            gold = audit.reference(label)
            require(gold is not None and len(gold) == size, "wrong reference")
            pages[key] = (raw.encode(), gold)
    require(not remaining and pages.keys() == cohort.keys(), "incomplete selection")
    return pages


def observe(name, paths, path, gold):
    if name == "trafilatura":
        cmd = [sys.executable, "-I", "-B", "-c", WORKER, path]
    else:
        cmd = [paths[name], "article", path, *FLAGS]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT, check=False)
        if proc.returncode:
            blank = name in RELEASES and proc.returncode == 1 and not proc.stdout.strip()
            return counts(gold, "", "empty" if blank else "error")
        text = proc.stdout.decode("utf-8")
    except subprocess.TimeoutExpired:
        return counts(gold, "", "timeout")
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return counts(gold, "", "error")
    return counts(gold, text, "ok") if text.strip() else counts(gold, "", "empty")


def sites(values, cohort):
    groups = defaultdict(list)
    for key, value in values.items():
        groups[cohort[key][1]].append(value)
    return [mean(groups[k]) for k in sorted(groups)]


def interval(points):
    rng = Random(SEED)
    n = len(points)
    stats = sorted(fsum(rng.choices(points, k=n)) / n for _ in range(DRAWS))
    return [stats[249], stats[9749]]


def summarize(rows, cohort):
    require(list(rows) == sorted(cohort), "missing, extra or unordered page")
    languages = defaultdict(list)
    scores = {}
    for key, row in rows.items():
        language, _, _, _, size = cohort[key]
        languages[language].append(key)
        require(list(row) == list(READERS), "missing, extra or unordered reader")
        for length, hit, four, status, sha in row.values():
            require(
                all(type(i) is int and i >= 0 for i in (length, hit, four)),
                "invalid counts",
            )
            # Reordered windows can have different starting and ending tokens.
            # Each shared four-gram consumes a shared start and at least four words.
            shorter = min(size, length)
            require(
                hit <= shorter and four <= min(hit, max(0, shorter - 3)) and (not four or hit >= 4),
                "impossible overlap",
            )
            require(
                status in STATUSES and re.fullmatch(r"[0-9a-f]{64}", sha),
                "invalid status or digest",
            )
            if status == "ok":
                require(sha != digest(""), "empty output marked ok")
            else:
                require(length == 0 and sha == digest(""), "nonempty failed output")
    words = {}
    for name in READERS:
        words[name] = {k: f1(row[name], cohort[k][4], 1) for k, row in rows.items()}
        four = {k: f1(row[name], cohort[k][4], 4) for k, row in rows.items()}

        def describe(keys, name=name, four=four):
            statuses = Counter(rows[k][name][3] for k in keys)
            return {
                "pages": len(keys),
                "sites": len({cohort[k][1] for k in keys}),
                "statuses": {s: statuses[s] for s in STATUSES},
                "zero_tokens": sum(rows[k][name][0] == 0 for k in keys),
                "page_f1": mean(words[name][k] for k in keys),
                "page_four": mean(four[k] for k in keys),
            }

        scores[name] = {
            **describe(rows),
            "site_f1": mean(sites(words[name], cohort)),
            "site_four": mean(sites(four, cohort)),
            "languages": {lang: describe(keys) for lang, keys in sorted(languages.items())},
        }
    paired = {}
    for other in ("trafilatura", "previous"):
        delta = {k: words["candidate"][k] - words[other][k] for k in rows}
        groups = sites(delta, cohort)
        transitions = Counter(f"{row[other][3]} -> {row['candidate'][3]}" for row in rows.values())
        paired["candidate_minus_" + other] = {
            "site_difference": mean(groups),
            "paired95": interval(groups),
            "page_difference": mean(delta.values()),
            "better": sum(d > 0 for d in delta.values()),
            "worse": sum(d < 0 for d in delta.values()),
            "tied": sum(d == 0 for d in delta.values()),
            "statuses": dict(sorted(transitions.items())),
        }
    return {"readers": scores, "paired": paired}


def report(rows, cohort, frozen):
    return {
        "freeze_sha256": digest(frozen),
        "rows": rows,
        "summary": summarize(rows, cohort),
    }


def verify(data, cohort, frozen):
    require(data == report(data["rows"], cohort, frozen), "summary or freeze drift")


def measure(tmp, paths, archive, data, frozen, hashes):
    pages = load_pages(archive, data)
    rows = {}
    path = tmp / "page.html"
    for key in sorted(pages):
        raw, gold = pages[key]
        path.write_bytes(raw)
        rows[key] = {name: observe(name, paths, path, gold) for name in READERS}
    for key, path in paths.items():
        require(
            digest(path.read_bytes()) == hashes[key]["binary"],
            "reader changed during measurement",
        )
    require(freeze_bytes()[0] == frozen, "freeze changed during measurement")
    return report(rows, data["retained"], frozen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("select", "freeze", "check-freeze"):
        mode.add_argument("--" + flag, action="store_true")
    for flag in ("measure", "verify", "replay"):
        mode.add_argument("--" + flag, type=Path, metavar="REPORT")
    parser.add_argument("--releases", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if bool(args.releases) != bool(args.freeze or args.measure or args.replay):
        parser.error("provide --releases only for freeze, measurement or replay")
    if bool(args.archive) != bool(args.measure or args.replay):
        parser.error("provide --archive only for measurement or replay")
    data = select()
    if args.select:
        audit.show(data)
        return
    if args.freeze:
        require(not FROZEN.exists(), "freeze already exists")
        with TemporaryDirectory() as tmp:
            _, hashes = readers(args.releases, Path(tmp))
        base.save(FROZEN, {"protocol": protocol(), "sha256": hashes})
        return
    frozen, hashes = freeze_bytes()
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
    committed(frozen)
    with TemporaryDirectory() as tmp:
        paths, _ = readers(args.releases, Path(tmp), hashes)
        now = measure(Path(tmp), paths, args.archive, data, frozen, hashes)
    if args.replay:
        require(now == saved, "reader status, count or output digest changed")
        print("Matched all 1,171 pages for three readers")
    else:
        base.save(args.measure, now)
        print(json.dumps(now["summary"], indent=2))


if __name__ == "__main__":
    main()
