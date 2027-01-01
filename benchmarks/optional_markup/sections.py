"""Offline table-section benchmark. Pass two trusted CLIs, or --verify a saved JSON report."""

import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
from time import perf_counter_ns

BUILDS = ("previous", "candidate")
MODES = ("default", "repaired")
ENGINES = ("css", "xpath")
RUNS = [f"{b}.{m}.{e}" for b, m, e in product(BUILDS, MODES, ENGINES)]
BODY = ("tbody > tr > td:nth-child(2)", "//tbody/tr/td[2]")
DIRECT = ("table > " + BODY[0], "//table/tbody/tr/td[2]")
LARGE_ROWS = 1000
TRIALS = 5


def encoded(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True).encode()


def table(shape, cells, rows, sections):
    def end(tag, explicit):
        return f"</{tag}>" if explicit else ""

    def row(key, value, tag="td"):
        close = end(tag, cells)
        return f"<tr><{tag}>{key}{close}<{tag}>{value}{close}" + end("tr", rows)

    def section(tag, content):
        return f"<{tag}>{content}" + end(tag, sections)

    head = section("thead", row("Code", "Cost", "th"))
    if shape == "large":
        # Ten bodies of 100 rows, at the 1,000-value projection limit.
        body = "".join(section("tbody", "".join(row(f"R{i}", str(i)) for i in range(j, j + 100)))
                       for j in range(0, LARGE_ROWS, 100))
    else:
        oak = "Oak"
        if shape == "nested":
            oak += "<table>" + section("tbody", row("Leaf", "7")) + "</table>"
        first, second = row(oak, "10"), row("Pine", "20")
        if shape == "repeated":
            body = section("tbody", first) + section("tbody", second)
        else:
            body = section("tbody", first + second)
    foot = section("tfoot", row("Total", "X" if shape == "large" else "30"))
    return f"<table>{head}{body}{foot}</table>"


def fixtures():
    # Each bit records an explicit end tag, in cell / row / section order.
    for shape in ("plain", "repeated", "nested"):
        for bits in product((0, 1), repeat=3):
            page = table(shape, *bits)
            label = shape + "-" + "".join(map(str, bits))
            costs = ["7", "10", "20"] if shape == "nested" else ["10", "20"]
            probes = {
                "body": (*BODY, costs),
                "direct": (*DIRECT, costs),
                "foot": ("table > tfoot > tr > td:nth-child(2)", "//table/tfoot/tr/td[2]", ["30"]),
            }
            if shape == "nested":
                probes["inner"] = ("table " + DIRECT[0], "//table//table/tbody/tr/td[2]", ["7"])
            else:
                probes["head"] = ("table > thead > tr > th:nth-child(2)", "//table/thead/tr/th[2]", ["Cost"])
            for name, (css, xpath, expected) in probes.items():
                yield dict(id=f"{label}-{name}", page=page, css=css, xpath=xpath, expected=expected)


def large_table(explicit):
    return table("large", explicit, explicit, explicit)


def peers(rows):
    from lxml import etree, html

    output = subprocess.run(["node", Path(__file__).with_suffix(".mjs")], input=encoded(rows),
                            stdout=subprocess.PIPE, check=True, timeout=30)
    versions = json.loads(output.stdout)
    css = versions.pop("values")
    versions.update(python=platform.python_version(), lxml=etree.__version__,
                    libxml2=".".join(map(str, etree.LIBXML_VERSION)))
    xpath = [[str(node) if isinstance(node, str) else node.text_content()
              for node in html.fromstring(row["page"]).xpath(row["xpath"])] for row in rows]
    return versions, {"cheerio": css, "lxml": xpath}


def valid_values(values):
    return isinstance(values, list) and all(isinstance(v, str) for v in values)


def decode(line):
    # Keep errors distinct from successful empty arrays in every comparison.
    reply = json.loads(line)
    if reply.get("ok") is True and valid_values(reply.get("values")):
        return reply["values"]
    if reply.get("ok") is False and isinstance(reply.get("error"), str) and reply["error"]:
        return reply["error"]
    raise ValueError("invalid batch response")


def batch(binary, mode, engine, selector, frames, *, timed=False):
    args = [binary, "batch", engine, selector]
    if mode == "repaired":
        args.append("--repair-html")
    start = perf_counter_ns() if timed else None
    output = subprocess.run(args, input=frames, stdout=subprocess.PIPE, timeout=20)
    elapsed = perf_counter_ns() - start if timed else None
    values = [decode(line) for line in output.stdout.splitlines()]
    if output.returncode != int(any(isinstance(v, str) for v in values)):
        raise ValueError(f"batch exit {output.returncode} disagrees with replies for {selector}")
    return values, elapsed


def collect(binary, mode, engine, rows):
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        groups[row[engine]].append(i)
    results = [None] * len(rows)
    for selector, indexes in groups.items():
        frames = b"".join(encoded(rows[i]["page"]) + b"\n" for i in indexes)
        values, _ = batch(binary, mode, engine, selector, frames)
        for i, value in zip(indexes, values, strict=True):
            results[i] = value
    return results


def timings(binaries, page):
    frames = encoded(page) + b"\n"
    selectors = dict(zip(ENGINES, DIRECT, strict=True))
    results = {}
    # One untimed sample for consistency, then five fresh CLI processes per run.
    for i in range(TRIALS + 1):
        for name in RUNS[i:] + RUNS[:i]:
            build, mode, engine = name.split(".")
            (value,), elapsed = batch(binaries[build], mode, engine, selectors[engine], frames, timed=True)
            if i == 0:
                results[name] = {"result": value, "elapsed_ns": []}
            else:
                if value != results[name]["result"]:
                    raise ValueError(f"inconsistent output from {name}")
                results[name]["elapsed_ns"].append(elapsed)
    return results


def compare(results, expected):
    def status(v):
        return None if isinstance(v, list) else v

    scores = {}
    for name, values in results.items():
        scores[name] = {
            "exact": sum(a == b for a, b in zip(values, expected, strict=True)),
            "empty": values.count([]),
            "errors": sum(isinstance(v, str) for v in values),
        }
    changes = {}
    for engine in ENGINES:
        for a, b in (("previous.default", "candidate.default"), ("previous.repaired", "candidate.repaired"),
                     ("previous.default", "previous.repaired"), ("candidate.default", "candidate.repaired")):
            pairs = list(zip(results[f"{a}.{engine}"], results[f"{b}.{engine}"], expected, strict=True))
            changes[f"{a}->{b}.{engine}"] = {
                "changed": sum(x != y for x, y, _ in pairs),
                "new_nonempty": sum(x == [] and valid_values(y) and bool(y) for x, y, _ in pairs),
                "status_changed": sum(status(x) != status(y) for x, y, _ in pairs),
                "gained": sum(x != z == y for x, y, z in pairs),
                "lost": sum(x == z != y for x, y, z in pairs),
            }
    return {"total": len(expected), "scores": scores, "changes": changes}


def compare_rows(rows, results):
    if set(results) != {*RUNS, "lxml", "cheerio"}:
        raise ValueError("wrong comparison set")
    for name, values in results.items():
        if not isinstance(values, list) or any(
            not valid_values(v) and not (name in RUNS and isinstance(v, str) and v) for v in values
        ):
            raise ValueError(f"invalid results for {name}")
    scores = compare(results, [row["expected"] for row in rows])
    scores["peer_disagreements"] = [
        row["id"] for row, css, xpath in zip(rows, results["cheerio"], results["lxml"], strict=True)
        if css != xpath
    ]
    return scores


def summary(rows, results, large):
    if set(large) != {"omitted", "explicit"}:
        raise ValueError("wrong large-table set")
    scores = compare_rows(rows, results)
    scores["large"] = {}
    for kind, runs in large.items():
        page = large_table(kind == "explicit").encode()
        if set(runs) != set(RUNS):
            raise ValueError("missing large-table run")
        for trial in runs.values():
            samples = trial["elapsed_ns"]
            if len(samples) != TRIALS or any(type(n) is not int or n <= 0 for n in samples):
                raise ValueError("invalid timing samples")
            value = trial["result"]
            if not (valid_values(value) or isinstance(value, str) and value):
                raise ValueError("invalid large-table result")
        measured = compare({k: [v["result"]] for k, v in runs.items()}, [list(map(str, range(LARGE_ROWS)))])
        measured.update(bytes=len(page), rows=LARGE_ROWS, sha256=sha256(page).hexdigest(),
                        median_ns={k: median(v["elapsed_ns"]) for k, v in runs.items()})
        scores["large"][kind] = measured
    return scores


def verify_source(report, rows, *extra):
    if report["fixtures"] != rows or set(report["builds"]) != set(BUILDS):
        raise ValueError("wrong fixtures or build set")
    for build in report["builds"].values():
        if not re.fullmatch(r"spider \S+", build["version"]) or not re.fullmatch("[a-f0-9]{64}", build["sha256"]):
            raise ValueError("invalid build identity")
    for key in ("node", "cheerio", "parse5", "python", "lxml", "libxml2"):
        if not isinstance(report["versions"][key], str) or not report["versions"][key]:
            raise ValueError(f"missing {key} version")
    data = {key: report[key] for key in ("builds", "versions", "fixtures", "results", *extra)}
    if report["sha256"] != sha256(encoded(data)).hexdigest():
        raise ValueError("source data changed")


def verify(report):
    rows = list(fixtures())
    verify_source(report, rows, "large")
    if encoded(report["summary"]) != encoded(summary(rows, report["results"], report["large"])):
        raise ValueError("summary disagrees with recorded outputs")


def collect_runs(binaries, rows):
    versions, results = peers(rows)
    builds = {}
    for name, binary in binaries.items():
        version = subprocess.check_output([binary, "--version"], timeout=10).decode().strip()
        builds[name] = {"version": version, "sha256": sha256(binary.read_bytes()).hexdigest()}
        for mode, engine in product(MODES, ENGINES):
            results[f"{name}.{mode}.{engine}"] = collect(binary, mode, engine, rows)
    return builds, versions, results


def check_binaries(binaries, builds):
    for name, binary in binaries.items():
        if sha256(binary.read_bytes()).hexdigest() != builds[name]["sha256"]:
            raise ValueError(f"{name} binary changed")


def measure(binaries):
    rows = list(fixtures())
    builds, versions, results = collect_runs(binaries, rows)
    large = {kind: timings(binaries, large_table(kind == "explicit")) for kind in ("omitted", "explicit")}
    check_binaries(binaries, builds)
    report = dict(builds=builds, versions=versions, fixtures=rows, results=results, large=large)
    report["sha256"] = sha256(encoded(report)).hexdigest()
    report["summary"] = summary(rows, results, large)
    verify(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path, nargs="?")
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify and not (args.previous or args.candidate):
        verify(json.loads(args.verify.read_bytes()))
        print("Verified table-section fixtures, outputs, comparisons and timing summaries")
    elif not args.verify and args.previous and args.candidate:
        binaries = {key: getattr(args, key).resolve(strict=True) for key in BUILDS}
        print(encoded(measure(binaries)).decode())
    else:
        parser.error("provide previous and candidate binaries, or --verify PATH")


if __name__ == "__main__":
    main()
