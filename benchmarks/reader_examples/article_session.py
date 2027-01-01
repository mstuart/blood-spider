"""Compare Python article calls and sessions on the same 64 offline inputs.

Run from the repository root with Python 3.12. Use --spider ./spider to write
measurements to stdout or --verify FILE to check a report without the binary.
"""

import argparse
import json
import os
import platform
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from markdown_sessions.run import BINDING, METHODS, ORDERS, canonical, digest, unique
from webmain.run import digest as sha, require


def fixtures():
    pages, answers = [], []
    for n in range(64):
        title = f"High tide at pier {n}"
        first = f"Ferry {n} now leaves the east pier after high tide. Check with the harbor master before boarding."
        last = "Thanks for waiting at the café near the crossing."
        html = f"<article><h1>{title}</h1><p>{first}</p><p>{last}</p></article>"
        empty = n % 8 == 7
        pages.append(f"<nav>Route {n}</nav>" if empty else html)
        answers.append(dict(title="" if empty else title, author="", published="", canonical="",
                            text="" if empty else first + "\n\n" + last, blocks=0 if empty else 2))
    return pages, answers


def read(client, method, pages, groups):
    if method == "single":
        return [client.article(page) for page in pages]
    if method == "batch":
        return [r.unwrap() for r in client.article_many(pages)]
    if method == "fresh_micro":
        return [r.unwrap() for group in groups for r in client.article_many(group)]
    require(method == "session_micro", "unknown method")
    with client.article_session() as reader:
        return [r.unwrap() for group in groups for r in reader.article_many(group)]


def measure(binary):
    sys.path.insert(0, str(BINDING))
    import blood_spider

    source = BINDING / "blood_spider" / "__init__.py"
    require(Path(blood_spider.__file__).resolve() == source, "use the local Python client")
    cpu, = os.sched_getaffinity(0)
    identity = dict(cpu=cpu, python=platform.python_version(), binary=sha(binary.read_bytes()),
                    binding=sha(source.read_bytes()),
                    version=subprocess.check_output([binary, "--version"], text=True, timeout=10).strip())
    pages, answers = fixtures()
    groups = [pages[i:i + 8] for i in range(0, len(pages), 8)]
    client = blood_spider.Spider(binary)
    rounds = []
    for order in ORDERS * 3:
        row = []
        for method in order:
            start = perf_counter_ns()
            values = read(client, method, pages, groups)
            ns = perf_counter_ns() - start
            actual = [asdict(v) for v in values]
            require(actual == answers, method + " returned unexpected articles")
            row.append([method, ns, digest(actual)])
            del actual, values
        rounds.append(row)
    require(identity["binary"] == sha(binary.read_bytes()) and identity["binding"] == sha(source.read_bytes()),
            "build changed during measurement")
    return dict(environment=identity, rounds=rounds, inputs=digest(pages), runner=sha(Path(__file__).read_bytes()))


def summary(report):
    pages, answers = fixtures()
    expected = digest(answers)
    require(report["inputs"] == digest(pages) and report["runner"] == sha(Path(__file__).read_bytes()),
            "different inputs or runner")
    times = {method: [] for method in METHODS}
    for order, row in zip(ORDERS * 3, report["rounds"], strict=True):
        for name, (method, ns, fingerprint) in zip(order, row, strict=True):
            require(method == name and type(ns) is int and ns > 0 and fingerprint == expected, "invalid sample")
            times[name].append(ns)
    session = times["session_micro"]
    return dict(pages=len(pages), empty=sum(not a["text"] for a in answers), errors=0,
                median_ns={name: median(values) for name, values in times.items()},
                faster_rounds={name: sum(a < b for a, b in zip(session, times[name], strict=True))
                               for name in METHODS[:-1]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--spider", type=Path)
    mode.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        report = json.loads(args.verify.read_bytes(), object_pairs_hook=unique)
        require(canonical(report["summary"]) == canonical(summary(report)), "summary drift")
        print(json.dumps(report["summary"], indent=2))
    else:
        report = measure(args.spider.resolve(strict=True))
        print(json.dumps(dict(report, summary=summary(report)), separators=(",", ":")))
