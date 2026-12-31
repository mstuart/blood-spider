"""Freeze two releases before measuring the reserved WebMainBench sites."""

import argparse
import io
import json
import platform
import re
import subprocess
import sys
import tarfile
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run
from run import digest, require

FROZEN = HERE / "prospective-freeze.json"
RELEASES = {"candidate": "0.26.0", "previous": "0.25.0"}
FORMATS = {"md": ["markdown", "--main", "--large-file"], "text": ["article", "--text", "--large-file"]}
READERS = tuple(f"{reader}_{fmt}" for fmt in FORMATS for reader in (*RELEASES, "trafilatura"))
STATUSES = ("ok", "empty", "error", "timeout")
PRIOR = {
    "manifest.json": "d2e812e393ddff129bbc865930f89f482aa13b3094ab5f1992b9433238a17604",
    "development.py": "cac8b74c852c6c4699714a016bea04622d307b1158013782b331c4110130453f",
    "MEASUREMENT.md": "2076be281e4d57882993ee8c14b5849063295391e800409e3642c560731ce891",
    "run.py": "4d8843e66505a9d394195b28c53e27deb5124400874b1273259ebc03359866e4",
    "select_pages.py": "e782b1e1b56bea25c1b6e31cff28cc69198766a8626b2c773558f01b905c127d",
    "../articles/requirements.txt": "054b594fae5b12cf86fbcba4d70a3c21fbc69f2783f5c19a2b4ba261434a8c02",
}
RESERVE = "d3da15ae69ffc0c0b94fb0a9ac12406b5d0206c2f03c0c65b71a8692a3d01f4e"
SOURCES = ("PROSPECTIVE.md", "prospective.py", "test_prospective.py")


def select():
    for name, sha in PRIOR.items():
        require(digest((HERE / name).read_bytes()) == sha, f"prior file changed: {name}")
    manifest = json.loads(run.MANIFEST.read_bytes())
    dev = run.select()
    cohort = manifest["groups"]["reserve"]
    require(len(dev) == 176 and len({v[0] for v in dev.values()}) == 158, "wrong development cohort")
    require(len(cohort) == 212 and len({v[0] for v in cohort.values()}) == 147, "wrong reserve")
    require(digest(json.dumps(cohort, sort_keys=True, separators=(",", ":"))) == RESERVE, "reserve changed")
    for group, reserved in ((dev, False), (cohort, True)):
        for site, _, _ in group.values():
            require(
                (digest("spider/webmain/1/" + site)[0] >= "8") == reserved, "site assigned to wrong group"
            )
    ids = set(dev) | set(cohort) | set(manifest["excluded"])
    require(len(ids) == 545, "duplicate IDs")
    return cohort, ids, manifest["corpus"]


def protocol():
    pins = dict(line.split("==") for line in (HERE / "../articles/requirements.txt").read_text().splitlines())
    pins.update({"markdown-it-py": "4.0.0", "mdurl": "0.1.2"})
    return {
        "prior": PRIOR,
        "sources": {name: digest((HERE / name).read_bytes()) for name in SOURCES},
        "reserve": RESERVE,
        "pages": 212,
        "sites": 147,
        "versions": RELEASES,
        "flags": FORMATS,
        "primary": "md",
        "bootstrap_seed": 230545,
        "draws": 10000,
        "python": "3.12",
        "packages": pins,
        "target": "linux-x86_64",
    }


def freeze_bytes():
    raw = FROZEN.read_bytes()
    saved = json.loads(raw)
    require(set(saved) == {"protocol", "sha256"}, "wrong freeze format")
    require(saved["protocol"] == protocol(), "protocol, readers or scoring code changed")
    hashes = saved["sha256"]
    require(hashes.keys() == RELEASES.keys(), "wrong releases")
    for row in hashes.values():
        require(
            set(row) == {"archive", "binary", "checksums"}
            and all(re.fullmatch(r"[0-9a-f]{64}", sha) for sha in row.values()),
            "invalid release hashes",
        )
    require(len({r["binary"] for r in hashes.values()}) == 2, "same executable twice")
    return raw, hashes


def release(folder, number):
    name = f"blood-spider-{number}-linux-x86_64.tar.gz"
    base = folder / number
    sums = (base / "SHA256SUMS.txt").read_bytes()
    raw = (base / name).read_bytes()
    matches = [line for line in sums.decode().splitlines() if line.endswith("  " + name)]
    require(matches == [f"{digest(raw)}  {name}"], f"wrong or ambiguous release checksum for {name}")
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        entries = [m for m in archive if m.name == "spider"]
        require(
            len(entries) == 1 and entries[0].isfile() and 0 < entries[0].size <= 128 * 1024**2,
            "expected one regular CLI file",
        )
        body = archive.extractfile(entries[0]).read()
    require(body[:6] == b"\x7fELF\x02\x01" and body[18:20] == b"\x3e\x00", "wrong binary target")
    return body, {"archive": digest(raw), "binary": digest(body), "checksums": digest(sums)}


def readers(folder, tmp, frozen=None):
    require(
        sys.version_info[:2] == (3, 12) and sys.platform == "linux" and platform.machine() == "x86_64",
        "use Linux x86-64 and Python 3.12",
    )
    for package, pin in protocol()["packages"].items():
        require(version(package) == pin, f"expected {package}=={pin}")
    paths, hashes = {}, {}
    for key, number in RELEASES.items():
        body, hashes[key] = release(folder, number)
        paths[key] = tmp / key
        paths[key].write_bytes(body)
        paths[key].chmod(0o700)
    require(frozen is None or hashes == frozen, "release differs from freeze")
    for key, path in paths.items():
        output = subprocess.check_output([path, "--version"], timeout=10, text=True)
        require(output.strip() == "spider " + RELEASES[key], "wrong CLI version")
    return paths, hashes


def load_pages(raw, cohort, ids, corpus_sha):
    # No reader runs until all ID, input and reference checks have passed.
    require(digest(raw) == corpus_sha, "wrong corpus")
    seen, selected = set(), {}
    for line in io.BytesIO(raw):
        page = json.loads(line)
        key = digest(page["track_id"])
        require(key not in seen, "duplicate page")
        seen.add(key)
        if key in cohort:
            source, label = page["html"], page["groundtruth_content"]
            require(cohort[key][1:] == [digest(source), digest(label)], "input or reference changed")
            selected[key] = (source, label)
    require(seen == ids and selected.keys() == cohort.keys(), "incomplete selection")
    return selected


def observe(reader, paths, path, source, gold, md):
    name, fmt = reader.split("_")
    try:
        if name == "trafilatura":
            mode = "trafilatura_md" if fmt == "md" else "text"
            output, status = run.extract(None, None, source, mode)
        else:
            command, *flags = FORMATS[fmt]
            proc = subprocess.run(
                [paths[name], command, path, *flags], capture_output=True, timeout=30, check=False
            )
            if proc.returncode:
                status = "empty" if proc.returncode == 1 and not proc.stdout.strip() else "error"
                return run.counts(gold, "", status)
            output = proc.stdout.decode("utf-8")
            if not output.strip():
                return run.counts(gold, "", "empty")
            status = "ok"
        return run.counts(gold, output, status, md if fmt == "md" else None)
    except subprocess.TimeoutExpired:
        return run.counts(gold, "", "timeout")
    except Exception:  # noqa: BLE001 - a reader failure contributes zero, never remove its page
        return run.counts(gold, "", "error")


def summarize(rows, cohort):
    keys = sorted(cohort)
    require(list(rows) == keys, "missing, extra or unordered page")
    for entry in rows.values():
        require(set(entry) == {*READERS, "words"}, "missing or extra reader")
        size = entry["words"]
        for reader in READERS:
            length, hits, four, status, sha = entry[reader]
            require(all(type(x) is int and x >= 0 for x in (size, length, hits, four)), "invalid counts")
            require(hits <= min(size, length) and four <= max(0, hits - 3), "impossible overlap")
            require(status in STATUSES and re.fullmatch(r"[0-9a-f]{64}", sha), "invalid status or digest")
            if status == "ok":
                require(sha != digest(""), "empty output marked ok")
            else:
                require(length == 0 and sha == digest(""), "nonempty failed output")
    scores = {}
    for reader in READERS:
        values = [(rows[key][reader], rows[key]["words"]) for key in keys]
        statuses = Counter(row[3] for row, _ in values)
        scores[reader] = {
            "statuses": {status: statuses[status] for status in STATUSES},
            "zero_tokens": sum(row[0] == 0 for row, _ in values),
            "f1": mean(run.f1(row, size, 1) for row, size in values),
            "four": mean(run.f1(row, size, 4) for row, size in values),
        }
    paired = {}
    for fmt in FORMATS:
        a = "candidate_" + fmt
        for other in ("trafilatura", "previous"):
            b = other + "_" + fmt
            changes, sites, transitions = [], defaultdict(list), Counter()
            for key in keys:
                item = rows[key]
                delta = run.f1(item[a], item["words"], 1) - run.f1(item[b], item["words"], 1)
                changes.append(delta)
                sites[cohort[key][0]].append(delta)
                transitions[f"{item[b][3]} -> {item[a][3]}"] += 1
            paired[a + "_minus_" + b] = {
                "statuses": dict(sorted(transitions.items())),
                "better": sum(d > 0 for d in changes),
                "worse": sum(d < 0 for d in changes),
                "tied": changes.count(0),
                "difference": mean(changes),
                "paired95": run.interval({k: (sum(v), len(v)) for k, v in sites.items()}),
            }
    return {"readers": scores, "paired": paired}


def verify(report, cohort, frozen):
    require(set(report) == {"freeze_sha256", "python", "rows", "summary"}, "wrong report format")
    require(
        report["freeze_sha256"] == digest(frozen) and re.fullmatch(r"3\.12\.\d+", report["python"]),
        "wrong freeze or interpreter",
    )
    require(report["summary"] == summarize(report["rows"], cohort), "score or status drift")


def measure(tmp, paths, corpus, selection, frozen, hashes):
    cohort, ids, corpus_sha = selection
    # Fail before any page access if the configured libraries cannot load.
    import trafilatura

    require(callable(trafilatura.extract), "missing Trafilatura extractor")
    md = run.engine()
    pages = load_pages(corpus.read_bytes(), cohort, ids, corpus_sha)
    labels = {key: run.tokens(run.plain(target, md)) for key, (_, target) in pages.items()}
    rows = {}
    path = tmp / "page.html"
    for key in sorted(cohort):
        source, _ = pages[key]
        gold = labels[key]
        path.write_bytes(source.encode())
        row = {"words": len(gold)}
        for reader in READERS:
            row[reader] = observe(reader, paths, path, source, gold, md)
        rows[key] = row
    for name, binary in paths.items():
        require(digest(binary.read_bytes()) == hashes[name]["binary"], "reader changed during measurement")
    require(freeze_bytes()[0] == frozen, "freeze changed during measurement")
    return {
        "freeze_sha256": digest(frozen),
        "python": platform.python_version(),
        "rows": rows,
        "summary": summarize(rows, cohort),
    }


def save(path, data):
    payload = (json.dumps(data, indent=2) + "\n").encode()
    with path.open("xb") as f:
        f.write(payload)
    print(digest(payload), path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("select", "freeze", "check-freeze"):
        mode.add_argument("--" + flag, action="store_true")
    for flag in ("measure", "verify", "replay"):
        mode.add_argument("--" + flag, type=Path, metavar="REPORT")
    parser.add_argument("--releases", type=Path)
    parser.add_argument("--corpus", type=Path)
    args = parser.parse_args()
    if bool(args.releases) != bool(args.freeze or args.measure or args.replay):
        parser.error("provide --releases only for freeze, measurement or replay")
    if bool(args.corpus) != bool(args.measure or args.replay):
        parser.error("provide --corpus only for measurement or replay")
    selection = select()
    if args.select:
        print("Verified 212 reserved pages on 147 sites", RESERVE)
        return
    if args.freeze:
        require(not FROZEN.exists(), "freeze already exists")
        with TemporaryDirectory() as tmp:
            _, hashes = readers(args.releases, Path(tmp))
        save(FROZEN, {"protocol": protocol(), "sha256": hashes})
        return
    frozen, hashes = freeze_bytes()
    if args.check_freeze:
        print("Verified freeze", digest(frozen))
        return
    if args.verify or args.replay:
        report = json.loads((args.verify or args.replay).read_bytes())
        verify(report, selection[0], frozen)
        if args.verify:
            print(json.dumps(report["summary"], indent=2))
            return
    if args.measure:
        require(not args.measure.exists(), "provide a new output file")
    committed = subprocess.check_output(
        ["git", "--no-replace-objects", "show", f"HEAD:./{FROZEN.name}"], cwd=HERE
    )
    require(committed == frozen, "commit the freeze before measurement")
    with TemporaryDirectory() as tmp:
        paths, _ = readers(args.releases, Path(tmp), hashes)
        now = measure(Path(tmp), paths, args.corpus, selection, frozen, hashes)
    if args.replay:
        require(now["rows"] == report["rows"], "reader status, count or output digest changed")
        print("Matched all 212 pages for six readers")
    else:
        save(args.measure, now)
        print(json.dumps(now["summary"], indent=2))


if __name__ == "__main__":
    main()
