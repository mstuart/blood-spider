"""Check membership, freeze readers, or compare them on the final WCXB article reserve."""

import argparse
import gzip
import json
import logging
import platform
import re
import subprocess
import sys
from collections import defaultdict
from math import fsum
from pathlib import Path
from random import Random
from statistics import quantiles
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from wcxb import run as wcxb
from wcxb.run import digest, require

FROZEN = HERE / "freeze.json"
ARCHIVE = HERE / "results.json"
VERSIONS = dict(candidate="spider 0.22.0", previous="spider 0.21.0", trafilatura="2.4.0")
SOURCES = ("README.md", "run.py", "../wcxb/run.py", "../wcxb/membership.py", "../wcxb/source.py",
           "../articles/run.py", "../articles/requirements.txt", "../quality/run.py", "../snippets/run.py")
PINS = {
    "reserved/preselection.json": "8fc702c0edd971381b824faecc6465c9a12ac8164ed99868cf10d89075331504",
    "reserved/manifest.json": "c6b9ce37a407b2d91d07d307a329784ce7cb5076ff6ba57ccdb529e89f1780b1",
    "wcxb/manifest.json": "dd137847bf69ef371faebb130f45a6c1f9103859120596ece5c3cf3cf6c29fe1",
    "collections/manifest.json": "3aa1d755c36bbaf0b50dc6cf12bed131d1b04cea8892e5424798c1d8c808cc76",
}
MEMBERSHIP = "12a546bf578c01eef13978cac0eb8c131fcde23f15e67415f4608cf7d3827129"
RESERVE = "1dec8a457b4a3ecaa2452d4e6410abd0edf6d42ab7d92882ba1b47b8339c17bf"
SEED, DRAWS = 2200, 10000


def commitment(rows):
    return digest(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode())


def select():
    # The selection audit reads only previously published metadata.
    files = {}
    for name, pin in PINS.items():
        raw = (HERE.parent / name).read_bytes()
        require(digest(raw) == pin, f"{name} changed")
        files[name] = json.loads(raw)
    pool, prior, test, collections = (files[k] for k in PINS)
    require(pool["revision"] == prior["wcxb"] == test["wcxb"] == collections["wcxb"] == wcxb.REV,
            "different WCXB revisions")
    require(prior["pool"] == PINS["reserved/preselection.json"] and prior["reserve_sha256"] == RESERVE,
            "wrong reserve")
    sites = pool["rows"]
    excluded = {sites[k] for k in prior["exclusions"]}
    eligible = {k: d for k, d in sites.items() if d not in excluded}
    require(len(sites) == 670 and sites.keys() - eligible.keys() == prior["exclusions"].keys(),
            "incomplete domain exclusions")
    cohort = {k: d for k, d in eligible.items() if digest(("blood-spider:1700:" + d).encode())[0] >= "8"}
    require(eligible.keys() - cohort.keys() == prior["rows"].keys()
            and all(sites[k] == row[0] for k, row in prior["rows"].items()), "split drift")
    domains = set(cohort.values())
    require([len(cohort), len(domains)] == prior["groups"]["reserve"] == [295, 291]
            and commitment(cohort) == MEMBERSHIP, "wrong membership")
    for group, column in ((prior, 0), (test, 0), (collections["development"], 1), (collections["evaluation"], 1)):
        require(cohort.keys().isdisjoint(group["rows"])
                and domains.isdisjoint(row[column] for row in group["rows"].values()), "prior overlap")
    return cohort


def protocol():
    return dict(wcxb=wcxb.REV, membership_sha256=MEMBERSHIP, reserve_sha256=RESERVE,
                manifests=PINS, files={p: digest((HERE / p).read_bytes()) for p in SOURCES},
                versions=VERSIONS, seed=SEED, draws=DRAWS, python="3.12")


def frozen():
    saved = json.loads(FROZEN.read_bytes())
    require(saved["protocol"] == protocol(), "protocol or scorer changed")
    hashes = saved["executables"]
    require(set(hashes) == {"candidate", "previous"}
            and all(re.fullmatch("[a-f0-9]{64}", h) for h in hashes.values()), "invalid executable hashes")
    return hashes


def binaries(args):
    import trafilatura
    from quality.run import checked_versions

    checked_versions()
    require(sys.version_info[:2] == (3, 12) and trafilatura.__version__ == VERSIONS["trafilatura"],
            "use Python 3.12 and the pinned Trafilatura environment")
    return dict(candidate=args.candidate.resolve(strict=True), previous=args.previous.resolve(strict=True))


def identities(paths):
    hashes = {}
    for name, path in paths.items():
        info = wcxb.articles.binary_info(path)
        require(info["version"] == VERSIONS[name], f"unexpected {name} version")
        hashes[name] = info["sha256"]
    return hashes


def check_rows(rows, cohort):
    require(list(rows) == list(cohort) and all(row[0] == cohort[k] for k, row in rows.items()),
            "unexpected IDs, order or domains")
    require(commitment(rows) == RESERVE, "full WCXB reserve commitment mismatch")


def materialize(repo, cohort):
    # Buffer the entire cohort so no extraction starts before the full commitment matches.
    rows, pages = {}, []
    command = ["git", "--no-replace-objects", "-C", repo, "cat-file", "--batch"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        def blob(path):
            proc.stdin.write(f"{wcxb.REV}:dev/{path}\n".encode())
            proc.stdin.flush()
            _, kind, size = proc.stdout.readline().split()
            require(kind == b"blob", "missing fixture")
            raw = proc.stdout.read(int(size))
            require(len(raw) == int(size) and proc.stdout.read(1) == b"\n", "short read")
            return raw

        for key, site in cohort.items():
            label = blob(f"ground-truth/{key}.json")
            html = gzip.decompress(blob(f"html/{key}.html.gz"))
            html.decode("utf-8")
            item = json.loads(label)["ground_truth"]
            body = item["main_content"]
            rows[key] = [site, digest(html), digest(label), digest(body.encode()),
                         len(re.findall(r"\w+", body.lower())), len(item["with"]), len(item["without"])]
            pages.append((key, item, html))
        proc.stdin.close()
        require(proc.wait() == 0, "Git read failed")
    check_rows(rows, cohort)
    return rows, pages


def intervals(rows, readers):
    sites = defaultdict(list)
    for i, row in enumerate(rows.values()):
        sites[row[0]].append(i)
    peers = ("previous", "trafilatura")
    scores = {k: [wcxb.word_scores(row)[2] for row in r["rows"]] for k, r in readers.items()}
    clusters = [
        (len(ids), *(fsum(scores["candidate"][i] - scores[p][i] for i in ids) for p in peers))
        for ids in sites.values()
    ]
    rng = Random(SEED)
    samples = {peer: [] for peer in peers}
    for _ in range(DRAWS):
        n, *totals = map(fsum, zip(*rng.choices(clusters, k=len(clusters))))
        for peer, total in zip(peers, totals, strict=True):
            samples[peer].append(total / n)
    differences = {}
    for peer, values in samples.items():
        bounds = quantiles(values, n=40, method="inclusive")
        delta = readers["candidate"]["scores"]["word"]["f1"] - readers[peer]["scores"]["word"]["f1"]
        differences[peer] = dict(delta=round(delta, 8), low=round(bounds[0], 8), high=round(bounds[-1], 8))
    return dict(domains=len(sites), draws=DRAWS, seed=SEED, word_f1_differences=differences)


def summary(rows, fixtures):
    labels = [v[-2:] for v in fixtures.values()]
    # A page without labels on one side contributes to every other metric.
    result = wcxb.summary(rows, [[a or 1, b or 1] for a, b in labels])
    for i, name in enumerate(("with_rate", "without_rate")):
        rates = [r[7 + i] / l[i] for r, l in zip(rows, labels, strict=True) if l[i]]
        result[name] = fsum(rates) / len(rates) if rates else None
    return result


def verify(report, cohort, hashes):
    fixtures = report["fixtures"]
    check_rows(fixtures, cohort)
    require(report["freeze_sha256"] == digest(FROZEN.read_bytes())
            and report["wcxb"] == wcxb.REV and report["ids"] == list(cohort)
            and report["columns"] == wcxb.COLUMNS and re.fullmatch(r"3\.12\.\d+", report["python"]),
            "unexpected protocol or inputs")
    readers = report["readers"]
    require(set(readers) == set(VERSIONS), "wrong reader set")
    for name, reader in readers.items():
        require(reader["version"] == VERSIONS[name] and reader.get("sha256") == hashes.get(name),
                "reader identity changed")
        for fixture, tokens, row in zip(fixtures.values(), report["reference_tokens"], reader["rows"], strict=True):
            require(len(row) == len(wcxb.COLUMNS) and all(type(n) is int and n >= 0 for n in row[:-2]),
                    "invalid counts")
            hit, extra, missing, four, plus, minus, exact, yes, no, status, sha = row
            words, required, unwanted = fixture[-3:]
            require(hit + missing == words and type(tokens) is int and tokens > 0
                    and four + minus == max(1, tokens - 3), "wrong reference size")
            require(exact in (0, 1) and (not exact or extra + missing + plus + minus == 0), "exact match")
            require(yes <= required and no <= unwanted and re.fullmatch("[a-f0-9]{64}", sha), "invalid row")
            if status == "ok":
                require(sha != digest(b""), "empty success")
            else:
                error = r"exit -?[1-9]\d*|timeout|invalid UTF-8" if name in hashes else r"\w+"
                require(status in ("empty", "abstain") or re.fullmatch(error, status), "invalid status")
                require(hit + extra + four + plus + yes + no == 0 and (status == "empty" or sha == digest(b"")),
                        "nonempty failure")
        require(reader["scores"] == summary(reader["rows"], fixtures), "score drift")
    require(report["bootstrap"] == intervals(fixtures, readers), "interval drift")


def measure(repo, paths, cohort):
    import trafilatura

    hashes = frozen()
    require(subprocess.check_output(["git", "--no-replace-objects", "-C", HERE, "show", "HEAD:./freeze.json"])
            == FROZEN.read_bytes(), "commit freeze.json before reading the reserve")
    require(identities(paths) == hashes, "binary differs from freeze")
    logging.disable(logging.CRITICAL)
    fixtures, pages = materialize(repo, cohort)
    readers = {name: dict(version=v, rows=[]) for name, v in VERSIONS.items()}
    for name, sha in hashes.items():
        readers[name]["sha256"] = sha
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for _, item, html in pages:
            path.write_bytes(html)
            predictions = {name: wcxb.articles.extract(binary, path) for name, binary in paths.items()}
            try:
                result = trafilatura.extract(html.decode(), include_comments=False)
            except Exception as exc:  # All failures stay in the denominator.
                predictions["trafilatura"] = ("", type(exc).__name__)
            else:
                predictions["trafilatura"] = (result or "", "abstain" if result is None else "ok")
            for name, prediction in predictions.items():
                readers[name]["rows"].append(wcxb.count(item, *prediction))
    require(hashes == identities(paths) == frozen(), "binary or protocol changed during measurement")
    for reader in readers.values():
        reader["scores"] = summary(reader["rows"], fixtures)
    tokens = [len(wcxb.articles.TOKEN.findall(item["main_content"])) for _, item, _ in pages]
    return dict(wcxb=wcxb.REV, freeze_sha256=digest(FROZEN.read_bytes()), ids=list(cohort), fixtures=fixtures,
                reference_tokens=tokens, columns=wcxb.COLUMNS, python=platform.python_version(),
                readers=readers, bootstrap=intervals(fixtures, readers))


def replay(binary, repo, cohort, report):
    info = wcxb.articles.binary_info(binary)
    _, pages = materialize(repo, cohort)
    differences = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.html"
        for (key, item, html), row in zip(pages, report["readers"]["candidate"]["rows"], strict=True):
            path.write_bytes(html)
            if wcxb.count(item, *wcxb.articles.extract(binary, path)) != row:
                differences.append(key)
    require(wcxb.articles.binary_info(binary) == info, "binary changed during replay")
    require(not differences, f"output, status or counts changed for {differences}")
    print(info, len(pages), "pages matched")


def save(path, data):
    with path.open("x", encoding="utf-8") as output:
        json.dump(data, output, indent=2)
        output.write("\n")
    print(digest(path.read_bytes()), path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for name in ("select", "freeze", "measure", "verify"):
        modes.add_argument("--" + name, action="store_true")
    modes.add_argument("--replay", type=Path)
    for name in ("candidate", "previous", "output", "wcxb"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    cohort = select()
    if args.select:
        print(len(cohort), "pages,", len(set(cohort.values())), "domains, no prior WCXB overlap")
        print("membership_sha256", commitment(cohort))
        return
    wcxb.check_scoring()
    if (args.freeze or args.measure) and not (args.candidate and args.previous):
        parser.error("supply --candidate and --previous")
    if args.freeze:
        save(FROZEN, dict(protocol=protocol(), executables=identities(binaries(args))))
        return
    if (args.measure or args.replay) and not args.wcxb:
        parser.error("supply --wcxb")
    hashes = frozen()
    if args.measure:
        if not args.output or args.output.exists():
            parser.error("supply a new --output file")
        report = measure(args.wcxb, binaries(args), cohort)
        verify(report, cohort, hashes)
        save(args.output, report)
    else:
        if not args.output:
            checks = (HERE / "results.sha256").read_text().splitlines()
            require(checks == [f"{digest(p.read_bytes())}  {p.name}" for p in (FROZEN, ARCHIVE)], "archive changed")
        report = json.loads((args.output or ARCHIVE).read_bytes())
        verify(report, cohort, hashes)
        if args.replay:
            replay(args.replay.resolve(strict=True), args.wcxb, cohort, report)
            return
    print(report["bootstrap"])
    for name, reader in report["readers"].items():
        print(name, reader["scores"])


if __name__ == "__main__":
    main()
