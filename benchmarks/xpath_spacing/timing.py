"""Measure cold batch XPath on identical JSON Lines input. Linux only."""
import argparse
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
from platform import machine, python_version, release
from statistics import median
import subprocess
import sys
from tempfile import TemporaryFile
from time import perf_counter_ns, sleep

SIZES = (1024, 8192)
SELECTOR = "//article/p[contains(normalize-space(.), 'ferry departure')]/@id"
ENGINES = ("previous", "current", "lxml")
BREAKS = {"lf": "\n", "crlf": "\r\n"}
HERE = Path(__file__).resolve()
# A new interpreter and parser per run, a compiled selector per batch.
PEER = """
from lxml import etree, html
import json, sys
query = etree.XPath(sys.argv[1], smart_strings=False)
for frame in sys.stdin.buffer:
    doc = html.document_fromstring(json.loads(frame))
    print(json.dumps(dict(ok=True, values=query(doc)), separators=(',', ':')))
"""


def require(ok, what):
    if not ok:
        raise ValueError(what)


def work(sep, pages):
    expected, lines = [], []
    for i in range(pages):
        parts = []
        for j in range(16):
            key = f"p{i}-{j}"
            service = "ferry" if j == i % 16 else "bus"
            if service == "ferry":
                expected.append({"ok": True, "values": [key]})
            parts.append(f'<p id="{key}">Platform {j} serves the {service}{sep}departure from the north shore.</p>')
        doc = "<html><body><article>" + sep.join(parts) + "</article></body></html>"
        lines.append(json.dumps(doc) + "\n")
    return "".join(lines).encode(), expected


def trial(cmd, data, expected):
    with TemporaryFile() as inp, TemporaryFile() as out:
        inp.write(data)
        inp.seek(0)
        peak = samples = 0
        start = perf_counter_ns()
        with subprocess.Popen(cmd, stdin=inp, stdout=out) as child:
            status = Path(f"/proc/{child.pid}/status")
            while child.poll() is None:
                if perf_counter_ns() - start > 30_000_000_000:
                    child.kill()
                    raise TimeoutError(cmd[0])
                try:
                    rows = status.read_text().splitlines()
                except (FileNotFoundError, ProcessLookupError):
                    break
                for row in rows:
                    if row.startswith("VmHWM:"):
                        peak = max(peak, int(row.split()[1]))
                        samples += 1
                        break
                sleep(.002)
            code = child.wait(timeout=1)
            elapsed = perf_counter_ns() - start
        out.seek(0)
        require(code == 0 and [json.loads(line) for line in out] == expected, "invalid batch results")
        return dict(elapsed_ns=elapsed, sampled_hwm_kib=peak, samples=samples)


def summarize(report):
    require(report["script"] == sha256(HERE.read_bytes()).hexdigest(), "runner changed")
    pages = report["pages"]
    require(type(pages) is int and pages in SIZES and report["selector"] == SELECTOR, "wrong workload")
    require(report["versions"]["previous"] == "spider 0.60.0" and
            report["versions"]["current"] == "spider 0.61.0", "wrong Spider build")
    require(report["versions"]["lxml"] in ("6.1.1", "6.2.1"), "unexpected lxml version")
    require(set(report["cases"]) == set(BREAKS), "wrong inputs")
    scores = {}
    for name, sep in BREAKS.items():
        case = report["cases"][name]
        data, _ = work(sep, pages)
        require(case["input"] == sha256(data).hexdigest(), "input changed")
        times = {k: [] for k in ENGINES}
        peaks = {k: [] for k in ENGINES}
        sequence = [x for order in permutations(ENGINES) for x in order]
        require([r["engine"] for r in case["runs"]] == sequence, "wrong run order")
        for r in case["runs"]:
            engine = r["engine"]
            for key in ("elapsed_ns", "sampled_hwm_kib", "samples"):
                require(type(r[key]) is int and r[key] > 0, "invalid reading")
            require(r["samples"] >= 3, "too few memory samples")
            times[engine].append(r["elapsed_ns"])
            peaks[engine].append(r["sampled_hwm_kib"])
        scores[name] = {k: dict(pages_per_second=round(pages*1e9 / median(times[k]), 1),
                                hwm_mib=round(median(peaks[k])/1024, 2)) for k in ENGINES}
    return scores


def measure(before, binary, pages):
    from importlib.metadata import version
    cores = sorted(os.sched_getaffinity(0))
    require(len(cores) == 1, "use taskset -c to choose one CPU")
    builds = {"previous": before.resolve(strict=True), "current": binary.resolve(strict=True)}
    versions = {k: subprocess.check_output([v, "--version"], text=True).strip() for k, v in builds.items()}
    versions["lxml"] = version("lxml")
    report = dict(pages=pages, selector=SELECTOR, versions=versions, arch=machine(), kernel=release(),
                  python=python_version(), cpu=cores[0], script=sha256(HERE.read_bytes()).hexdigest(),
                  binaries={k: sha256(v.read_bytes()).hexdigest() for k, v in builds.items()}, cases={})
    commands = {k: [v, "batch", "xpath", SELECTOR, "--repair-html"] for k, v in builds.items()}
    commands["lxml"] = [sys.executable, "-IB", "-c", PEER, SELECTOR]
    for name, sep in BREAKS.items():
        data, expected = work(sep, pages)
        for cmd in commands.values():
            trial(cmd, data, expected)
        runs = [dict(engine=k, **trial(commands[k], data, expected))
                for order in permutations(ENGINES) for k in order]
        report["cases"][name] = dict(input=sha256(data).hexdigest(), runs=runs)
    report["summary"] = summarize(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--pages", type=int, choices=SIZES)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path)
    mode.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        if args.before or args.spider or args.pages:
            parser.error("--verify takes only a saved report")
        report = json.loads(args.verify.read_bytes())
        require(summarize(report) == report["summary"], "summary disagrees with measurements")
    else:
        if not args.before or not args.spider:
            parser.error("provide --before and --spider")
        report = measure(args.before, args.spider, args.pages or SIZES[0])
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
            f.write("\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
