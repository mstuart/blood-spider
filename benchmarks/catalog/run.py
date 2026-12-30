"""Time public selector APIs on a pinned, local album catalog."""
import argparse
import csv
import hashlib
from importlib.metadata import version
import itertools
import json
import math
from pathlib import Path
import platform
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENGINES = ("Blood Spider", "Scrapling", "lxml", "Cheerio", "goquery")
FIELDS = ("artist", "album", "score", "review", "cover")
FIXTURE = {"file": "goquery@v1.14.0/testdata/metalreview.html", "bytes": 40572,
           "sha256": "249760a5f8a33f6d48c703e4f116122722adc51865649c493167c064058a0564"}
PROFILES = {"full": (5, 20, 20), "quick": (1, 2, 2)}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def labels():
    with (HERE / "expected.tsv").open(encoding="utf8", newline="") as stream:
        header, *rows = csv.reader(stream, delimiter="\t")
    require(tuple(header) == FIELDS and len(rows) == 40 and
            all(len(row) == 5 and all(row) for row in rows), "invalid label table")
    return [list(col) for col in zip(*rows)]


def score(expected, columns):
    require(isinstance(columns, list) and len(columns) == len(FIELDS), "invalid column count")
    differences = []
    correct = 0
    for field, want, got in zip(FIELDS, expected, columns):
        require(isinstance(got, list), "invalid column")
        for i in range(max(len(want), len(got))):
            if i < min(len(want), len(got)) and want[i] == got[i]:
                correct += 1
                continue
            difference = dict(field=field, position=i + 1)
            if i < len(want):
                difference["expected"] = want[i]
            if i < len(got):
                difference["actual"] = got[i]
            differences.append(difference)
    return dict(correct=correct, differences=differences)


def schedule(batches):
    rng = random.Random(417)
    for batch in range(batches):
        order = list(itertools.product(ENGINES, ("parse", "reuse")))
        rng.shuffle(order)
        for engine, mode in order:
            yield batch + 1, engine, mode


def summarize(report):
    batches, warmup, measured = PROFILES[report["profile"]]
    expected = labels()
    require(report["input"] == FIXTURE, "unexpected input")
    require(report["labels_sha256"] == digest(HERE / "expected.tsv"), "label hash differs")
    results = {}
    scores = [score(expected, columns) for columns in report["outputs"]]
    for run, (batch, engine, mode) in zip(report["runs"], schedule(batches), strict=True):
        require((run["batch"], run["engine"], run["mode"]) == (batch, engine, mode),
                "wrong engine, mode, or order")
        key = engine + "/" + mode
        item = results.setdefault(key, dict(exact=0, checked=0, times=[]))
        require(len(run["ns"]) == len(run["output_ids"]) == warmup + measured, "short batch")
        for index, (ns, output_id) in enumerate(zip(run["ns"], run["output_ids"])):
            require(type(ns) is int and ns > 0, "invalid time")
            require(type(output_id) is int and 0 <= output_id < len(scores), "unknown output")
            item["checked"] += 1
            item["exact"] += int(not scores[output_id]["differences"])
            if index >= warmup:
                item["times"].append(ns)
    for item in results.values():
        times = sorted(item.pop("times"))
        if item["exact"] == item["checked"]:
            item["median_ms"] = round(statistics.median(times) / 1e6, 4)
            item["p95_ms"] = round(times[math.ceil(0.95 * len(times)) - 1] / 1e6, 4)
    return dict(scores=scores, results=results)


def command(*args, cwd=HERE):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def build(base):
    root = base / "spider"
    shutil.copytree(ROOT / "src", root / "src")
    for file in ("package.blood", "package.lock"):
        shutil.copy(ROOT / file, root)
    shutil.copy(HERE / "worker.blood", root / "src/benchmark_main.blood")
    main = root / "src/main.blood"
    main.write_text(main.read_text().replace("pub fn main()", "pub fn cli()"))
    command("git", "init", "-q", cwd=root)
    command("blood", "pkg", "fetch", cwd=root)
    command("blood", "build", "--frozen", "--release", "-o", "bench", cwd=root)
    command("go", "build", "-buildvcs=false", "-mod=readonly", "-o", base / "goquery", ".")
    return {
        "Blood Spider": [root / "bench"],
        "Scrapling": [sys.executable, HERE / "worker.py", "Scrapling"],
        "lxml": [sys.executable, HERE / "worker.py", "lxml"],
        "Cheerio": ["node", HERE / "worker.mjs"],
        "goquery": [base / "goquery"],
    }


def measure(base, profile):
    module = "github.com/PuerkitoBio/goquery"
    fixture = Path(command("go", "list", "-m", "-f", "{{.Dir}}", module)) / "testdata/metalreview.html"
    require(fixture.stat().st_size == FIXTURE["bytes"] and digest(fixture) == FIXTURE["sha256"],
            "unexpected Metal Review fixture")
    programs = build(base)
    versions = {name: version(name) for name in ("scrapling", "lxml", "cssselect")}
    versions.update(python=platform.python_version(), blood=command("blood", "--version"),
                    spider=re.search(r'version: "([^"]+)"', (ROOT / "package.blood").read_text())[1],
                    go=command("go", "version"), goquery=command("go", "list", "-m", module),
                    node=command("node", "--version"),
                    cheerio=json.loads((HERE.parent / "node_modules/cheerio/package.json").read_text())["version"])
    cpuinfo = Path("/proc/cpuinfo")
    cpu = platform.machine()
    if cpuinfo.exists():
        cpu = next((line.split(":", 1)[1].strip() for line in cpuinfo.read_text().splitlines()
                    if line.startswith("model name")), cpu)
    files = ["src/query.blood", "src/extract.blood", "package.lock"]
    report = dict(profile=profile, platform=platform.system() + " " + platform.machine(),
                  cpu=cpu, versions=versions, input=FIXTURE, labels_sha256=digest(HERE / "expected.tsv"),
                  source_sha256={f: digest(base / "spider" / f) for f in files},
                  outputs=[], runs=[])
    batches, warmup, measured = PROFILES[profile]
    count = warmup + measured
    for batch, engine, mode in schedule(batches):
        raw = subprocess.check_output([*programs[engine], fixture, mode, str(count)], timeout=120)
        times, ids = [], []
        for line in raw.splitlines():
            ns, columns = json.loads(line)
            if columns not in report["outputs"]:
                report["outputs"].append(columns)
            ids.append(report["outputs"].index(columns))
            times.append(ns)
        report["runs"].append(dict(batch=batch, engine=engine, mode=mode, ns=times, output_ids=ids))
    report["summary"] = summarize(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path, nargs="?", const=HERE / "results.json",
                        help="Recompute scores and timings without building any worker")
    parser.add_argument("--out", type=Path, default=Path("local-catalog.json"))
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    if args.verify:
        report = json.loads(args.verify.read_text())
        require(report["summary"] == summarize(report), "summary differs from the raw data")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            report = measure(Path(tmp), "quick" if args.quick else "full")
        args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    for key, item in report["summary"]["results"].items():
        print(key, item)
    if any(item["differences"] for item in report["summary"]["scores"]):
        raise SystemExit("See summary.scores for differing columns and positions.")


if __name__ == "__main__":
    main()
