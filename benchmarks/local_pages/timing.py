"""Measure local comparison commands on generated copies of the two MIT examples."""

import hashlib
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter_ns, sleep

HERE = Path(__file__).resolve().parent


def fixtures(root):
    originals = json.loads((HERE / "sample.json").read_text("utf-8"))
    pages = []
    for i in range(32):
        for page in originals:
            key = f'{page["id"]}-{i}'
            text = (HERE / page["html"]).read_text("utf-8")
            needle = "Quarry Street" if page["kind"] == "article" else "platform two"
            replacement = f"{needle} {i + 1}"
            if text.count(needle) != 1 or page["reference"].count(needle) != 1:
                raise ValueError("fixture text has changed")
            (root / (key + ".html")).write_text(text.replace(needle, replacement), encoding="utf-8")
            pages.append(dict(page, id=key, html=key + ".html",
                              reference=page["reference"].replace(needle, replacement)))
    manifest = root / "pages.json"
    manifest.write_text(json.dumps(pages), encoding="utf-8")
    return manifest


def pss(pid):
    try:
        lines = Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()
        return next((int(line.split()[1]) for line in lines if line.startswith("Pss:")), 0)
    except (FileNotFoundError, ProcessLookupError):
        return 0


def children(pid):
    # Some Linux builds omit the optional /proc/<pid>/task/<pid>/children.
    for entry in Path("/proc").iterdir():
        if entry.name.isdecimal():
            try:
                fields = (entry / "stat").read_text().rsplit(")", 1)[-1].split()
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue
            if len(fields) > 1 and fields[1] == str(pid):
                yield entry.name


def memory(command, root):
    # Measure separately so polling doesn't enter the timing samples. A file
    # lets the child finish even if the JSON report exceeds pipe capacity.
    peak = 0
    with (root / "report.json").open("w+b") as output, subprocess.Popen(command, stdout=output) as proc:
        deadline = monotonic() + 90
        try:
            while proc.poll() is None:
                if monotonic() > deadline:
                    raise TimeoutError("comparison timed out")
                peak = max(peak, pss(proc.pid) + sum(pss(pid) for pid in children(proc.pid)))
                sleep(0.01)
            if proc.wait(timeout=5) or peak <= 0:
                raise ValueError("invalid memory pass")
        finally:
            if proc.poll() is None:
                proc.kill()
        output.seek(0)
        return peak, output.read()


def measure(binary):
    if sys.platform != "linux" or len(os.sched_getaffinity(0)) != 1:
        raise ValueError("pin to one Linux CPU")
    ns = {"once": [], "persistent": []}
    peaks = {name: [] for name in ns}
    reference = None
    with TemporaryDirectory() as folder:
        root = Path(folder)
        manifest = fixtures(root)
        base = [sys.executable, "-IB", str(HERE / "compare.py"), str(manifest), "--spider", str(binary)]
        for pair in range(13):
            for mode in (ns if pair % 2 else reversed(ns)):
                command = base + (["--persistent"] if mode == "persistent" else [])
                if pair <= 8:
                    start = perf_counter_ns()
                    report = subprocess.check_output(command, timeout=90)
                    elapsed = perf_counter_ns() - start
                    if pair:
                        ns[mode].append(elapsed)
                else:
                    high, report = memory(command, root)
                    peaks[mode].append(high)
                if reference is None:
                    reference = report
                if report != reference:
                    raise ValueError("reader output changed")
    data = json.loads(reference)
    if len(data["rows"]) != 64:
        raise ValueError("unexpected number of pages")
    return dict(python=data["python"], packages=data["packages"], binary=data["spider_sha256"],
                arch=platform.machine(), report_sha256=hashlib.sha256(reference).hexdigest(),
                summary=data["summary"], ns=ns, sampled_peak_pss_kib=peaks,
                median_ms={key: median(samples) / 1e6 for key, samples in ns.items()},
                median_sampled_peak_mib={key: median(samples) / 1024 for key, samples in peaks.items()})


if __name__ == "__main__":
    print(json.dumps(measure(Path(sys.argv[1]).resolve()), indent=2))
