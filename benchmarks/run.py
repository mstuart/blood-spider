"""Rebuild and compare public selector APIs on byte-identical local documents."""
import argparse
from importlib.metadata import version
import hashlib
import json
import math
from pathlib import Path
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
WARMUP = 5
SAMPLES = 10
BATCHES = 5
RNG = random.Random(417)


def command(*args, cwd=HERE):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def build(base, blood_only=False):
    # Keep package identity, source files, dependency hashes and build flags.
    root = base / "spider"
    shutil.copytree(REPO / "src", root / "src")
    shutil.copy(HERE / "worker.blood", root / "src/benchmark_main.blood")
    shutil.copy(REPO / "package.lock", root)
    main = root / "src/main.blood"
    main.write_text(main.read_text().replace("pub fn main()", "pub fn cli()"))
    manifest = (REPO / "package.blood").read_text()
    (root / "package.blood").write_text(manifest)
    command("git", "init", "-q", cwd=root)
    command("blood", "pkg", "fetch", cwd=root)
    command("blood", "build", "--frozen", "--release", "-o", "bench", cwd=root)
    if blood_only:
        return [root / "bench"]
    command("go", "build", "-mod=readonly", "-o", base / "goquery", ".")
    return {
        "Blood Spider": [root / "bench"],
        "Scrapling": [sys.executable, HERE / "worker.py", "Scrapling"],
        "Beautiful Soup": [sys.executable, HERE / "worker.py", "Beautiful Soup"],
        "lxml": [sys.executable, HERE / "worker.py", "lxml"],
        "Cheerio": ["node", HERE / "worker.mjs"],
        "goquery": [base / "goquery"],
    }


def fixture(size, mode):
    parts = ['<!doctype html><html><head><meta charset="utf-8"></head><body>']
    values = []
    for i in range(size):
        name = f"Café &amp; Tea {i:05}"
        path = f"/item/{i}?v=1&amp;x=2"
        parts.append(f'<article class="product" data-id="{i}"><a class="title" href="{path}">'
                     f'{name}</a><b class="price">{i % 100}.00</b></article>')
        values.append((path if mode == "href" else name).replace("&amp;", "&"))
    parts.append('<a class="title" href="/help">Ignore this</a></body></html>')
    return "".join(parts).encode("utf-8"), values


def run(cmd, path, mode, count, expected):
    start = time.perf_counter_ns()
    raw = subprocess.check_output([*cmd, path, mode, str(count)], timeout=120)
    elapsed = time.perf_counter_ns() - start
    times = []
    for line in raw.splitlines():
        ns, values = json.loads(line)
        if values != expected or ns <= 0:
            raise ValueError(f"Output mismatch from {cmd!r} on {path.name} {mode}")
        times.append(ns)
    if len(times) != count:
        raise ValueError("Incomplete output")
    return times, elapsed


def run_suite(base, out, quick=False):
    programs = build(base)
    versions = {pkg: version(pkg) for pkg in ("scrapling", "lxml", "beautifulsoup4", "soupsieve", "cssselect")}
    versions.update(python=platform.python_version(), blood=command("blood", "--version"),
                    node=command("node", "-v"), go=command("go", "version"),
                    goquery=command("go", "list", "-m", "github.com/PuerkitoBio/goquery"),
                    cheerio=json.loads((HERE / "node_modules/cheerio/package.json").read_text())["version"])
    cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith("model name")), platform.machine()) if Path("/proc/cpuinfo").exists() else platform.machine()
    batches = 1 if quick else BATCHES
    samples = 2 if quick else SAMPLES
    result = dict(cpu=cpu, platform=platform.system() + " " + platform.machine(), versions=versions,
                  batches=batches, warmup=WARMUP, samples=samples, results=[])
    for size, mode in ((30, "text"), (1000, "text"), (1000, "href")):
        document, expected = fixture(size, mode)
        path = base / "input.html"
        path.write_bytes(document)
        records = {name: dict(name=name, size=size, mode=mode, bytes=len(document),
                              sha256=hashlib.sha256(document).hexdigest(), warm_ns=[], cold_ns=[])
                   for name in programs}
        for batch in range(batches):
            order = list(programs)
            RNG.shuffle(order)
            for name in order:
                cmd = programs[name]
                times, _ = run(cmd, path, mode, WARMUP + samples, expected)
                records[name]["warm_ns"].extend(times[WARMUP:])
                if size == 30:
                    _, elapsed = run(cmd, path, mode, 1, expected)
                    records[name]["cold_ns"].append(elapsed)
        for item in records.values():
            times = sorted(item["warm_ns"])
            item["median_ms"] = round(statistics.median(times) / 1e6, 4)
            item["p95_ms"] = round(times[math.ceil(len(times) * 0.95) - 1] / 1e6, 4)
            if item["cold_ns"]:
                item["cold_median_ms"] = round(statistics.median(item["cold_ns"]) / 1e6, 4)
            print(size, mode, item["name"], item["median_ms"], item["p95_ms"], item.get("cold_median_ms", ""), flush=True)
            result["results"].append(item)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="Check outputs with fewer repetitions")
    parser.add_argument("--out", type=Path, default=Path("local-results.json"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        run_suite(Path(tmp), args.out, args.quick)
