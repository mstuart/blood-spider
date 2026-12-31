"""Verify reserved WCXB evidence or compare Spider releases on preselected domains."""

import argparse
import gzip
import json
import platform
import re
import subprocess
import sys
from collections import defaultdict
from hashlib import sha256
from math import fsum
from pathlib import Path
from random import Random
from statistics import quantiles
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
PIN = "c6b9ce37a407b2d91d07d307a329784ce7cb5076ff6ba57ccdb529e89f1780b1"
ARCHIVE_PIN = "a1b3c0d16b9eb48796ea5a5256320543519ccf429edecc8b3344aea6666da734"
FROZEN = {
    "candidate": ("spider 0.16.0", "5a02757ad157baa95ec6510f78f523c41d32a76af1f008d90cbba34857ea9db7"),
    "previous": ("spider 0.15.0", "f235ab94c0b983d7fa1b3863007d3b2907bc180e21f9ba0fb28c56a31afe6472"),
}
SEED, DRAWS = 1700, 10000


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def manifest():
    raw = (HERE / "manifest.json").read_bytes()
    require(digest(raw) == PIN, "selection changed")
    data = json.loads(raw)
    require(data["wcxb"] == wcxb.REV, "wrong upstream commit")
    pool = (HERE / "preselection.json").read_bytes()
    require(digest(pool) == data["pool"], "preselection changed")
    pool = json.loads(pool)["rows"]
    rows = data["rows"]
    require(len(rows) + len(data["exclusions"]) + data["groups"]["reserve"][0] == len(pool),
            "incorrect denominator")
    excluded = {pool[k] for k in data["exclusions"]}
    eligible = {k for k, d in pool.items() if d not in excluded and
                digest(("blood-spider:1700:" + d).encode())[0] < "8"}
    require(set(rows) == eligible and all(pool[k] == row[0] for k, row in rows.items()), "split mismatch")
    require(data["groups"]["evaluation"] == [len(rows), len({r[0] for r in rows.values()})],
            "invalid page or domain count")
    return rows


def selected(repo, rows):
    # Read only eligible development blobs. Never check out or execute corpus code.
    cmd = ["git", "--no-replace-objects", "-C", str(repo), "cat-file", "--batch"]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        def blob(path):
            proc.stdin.write(f"{wcxb.REV}:dev/{path}\n".encode())
            proc.stdin.flush()
            _, kind, size = proc.stdout.readline().split()
            require(kind == b"blob", "not a blob")
            data = proc.stdout.read(int(size))
            require(proc.stdout.read(1) == b"\n", "short read")
            return data

        for key, (_, *expected) in rows.items():
            label = blob(f"ground-truth/{key}.json")
            html = gzip.decompress(blob(f"html/{key}.html.gz"))
            html.decode()
            item = json.loads(label)["ground_truth"]
            body = item["main_content"]
            actual = [digest(html), digest(label), digest(body.encode()), len(re.findall(r"\w+", body.lower())),
                      len(item["with"]), len(item["without"])]
            require(expected == actual, f"fixture changed {key}")
            yield key, item, html
        proc.stdin.close()
        require(proc.wait() == 0, "git failed")


def intervals(rows, readers):
    sites = defaultdict(list)
    for index, (site, *_) in enumerate(rows.values()):
        sites[site].append(index)
    peers = ("previous", "trafilatura")
    scores = {name: [wcxb.word_scores(r)[2] for r in run["rows"]] for name, run in readers.items()}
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
        differences[peer] = {"delta": round(delta, 8), "low": round(bounds[0], 8), "high": round(bounds[-1], 8)}
    return dict(domains=len(sites), draws=DRAWS, seed=SEED, word_f1_differences=differences)


def verify(report, rows, frozen):
    require(report["wcxb"] == wcxb.REV and report["manifest"] == PIN and report["ids"] == list(rows),
            "wrong inputs")
    require(report["columns"] == wcxb.COLUMNS, "wrong count columns")
    readers = report["readers"]
    require(set(readers) == {*FROZEN, "trafilatura"}, "wrong reader set")
    require(readers["trafilatura"]["version"] == "2.4.0", "wrong peer version")
    for name, reader in readers.items():
        if name in FROZEN:
            version, pin = FROZEN[name]
            require(reader["version"] == version and re.fullmatch("[0-9a-f]{64}", reader["sha256"]),
                    "unexpected build metadata")
            if frozen:
                require(reader["sha256"] == pin, "wrong frozen binary")
        for fixture, counts in zip(rows.values(), reader["rows"], strict=True):
            require(len(counts) == len(wcxb.COLUMNS) and all(type(v) is int and v >= 0 for v in counts[:-2]),
                    "invalid counts")
            hits, extra, missing, four, plus, minus, exact, yes, no, status, output = counts
            words, required, unwanted = fixture[-3:]
            require(hits + missing == words and four + minus == max(1, words - 3), "wrong reference size")
            require(exact in (0, 1) and (not exact or plus + minus == 0), "exact match")
            require(yes <= required and no <= unwanted, "snippet mismatch")
            require(re.fullmatch("[0-9a-f]{64}", output) and isinstance(status, str) and status,
                    "invalid output")
            if status != "ok":
                require(hits + extra + four + plus + yes + no == 0, "nonempty failure")
                require(status == "empty" or output == digest(b""), "failure with output")
            else:
                require(output != digest(b""), "empty success")
        require(wcxb.summary(reader["rows"], [v[-2:] for v in rows.values()]) == reader["scores"],
                "score drift")
    require(report["bootstrap"] == intervals(rows, readers), "interval drift")


def measure(args, rows):
    import trafilatura
    from quality.run import checked_versions

    checked_versions()
    binaries = {name: getattr(args, name).resolve(strict=True) for name in FROZEN}
    readers = {name: wcxb.articles.binary_info(path) for name, path in binaries.items()}
    for name, (version, pin) in FROZEN.items():
        require(readers[name]["version"] == version, "unexpected Spider version")
        if args.frozen:
            require(readers[name]["sha256"] == pin, "not a frozen binary")
    readers["trafilatura"] = {"version": trafilatura.__version__}
    for reader in readers.values():
        reader["rows"] = []
    pages = list(selected(args.wcxb, rows))
    require([item[0] for item in pages] == list(rows), "page order")
    with TemporaryDirectory() as temp:
        path = Path(temp) / "page.html"
        for _, item, html in pages:
            path.write_bytes(html)
            predictions = {k: wcxb.articles.extract(binary, path) for k, binary in binaries.items()}
            try:
                result = trafilatura.extract(html.decode(), include_comments=False)
            except Exception as exc:  # Every reader failure remains in the scores.
                predictions["trafilatura"] = ("", type(exc).__name__)
            else:
                predictions["trafilatura"] = (result or "", "abstain" if result is None else "ok")
            for name, pred in predictions.items():
                readers[name]["rows"].append(wcxb.count(item, *pred))
    for name, reader in readers.items():
        if name in binaries:
            require(wcxb.articles.binary_info(binaries[name])["sha256"] == reader["sha256"], "binary changed")
        reader["scores"] = wcxb.summary(reader["rows"], [v[-2:] for v in rows.values()])
    return dict(wcxb=wcxb.REV, manifest=PIN, ids=list(rows), columns=wcxb.COLUMNS,
                python=platform.python_version(), readers=readers, bootstrap=intervals(rows, readers))


def replay(binary, repo, rows, report):
    info = wcxb.articles.binary_info(binary)
    differences = []
    with TemporaryDirectory() as temp:
        path = Path(temp) / "page.html"
        for (key, item, html), expected in zip(selected(repo, rows), report["readers"]["candidate"]["rows"],
                                               strict=True):
            path.write_bytes(html)
            if wcxb.count(item, *wcxb.articles.extract(binary, path)) != expected:
                differences.append(key)
    require(info == wcxb.articles.binary_info(binary), "binary changed")
    require(not differences, f"output, status or counts changed for {differences}")
    print(info, len(rows), "pages matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ("verify", "measure", "check-inputs"):
        mode.add_argument("--" + name, action="store_true")
    mode.add_argument("--replay", type=Path)
    for name in ("wcxb", "candidate", "previous", "output"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--benchmarks", type=Path, default=HERE.parent)
    parser.add_argument("--frozen", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(args.benchmarks.resolve()))
    from wcxb import run as wcxb

    pages = manifest()
    if not args.verify and not args.wcxb:
        parser.error("--wcxb required to access the pinned corpus")
    if args.check_inputs:
        print(sum(1 for _ in selected(args.wcxb, pages)), "verified pages")
        sys.exit(0)
    wcxb.check_scoring()
    if args.measure:
        if not all((args.output, args.candidate, args.previous)) or args.output.exists():
            parser.error("supply --candidate, --previous and a new --output file")
        report = measure(args, pages)
        with args.output.open("x") as output:
            json.dump(report, output, indent=2)
            output.write("\n")
        verify(report, pages, args.frozen)
    else:
        if args.replay and args.output:
            parser.error("--replay uses the archived report")
        data = (args.output or HERE / "results.json").read_bytes()
        if not args.output:
            require(digest(data) == ARCHIVE_PIN, "archive changed")
        report = json.loads(data)
        verify(report, pages, args.frozen or not args.output)
        if args.replay:
            replay(args.replay.resolve(strict=True), args.wcxb, pages, report)
            sys.exit(0)
    print(report["bootstrap"])
    for name, reader in report["readers"].items():
        print(name, reader["scores"])
