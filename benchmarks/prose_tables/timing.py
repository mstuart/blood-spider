"""Time one warm Python call per generated page, checking against run.py outputs.

Each reader sees each page once before timing and eight times during timing.
Spider includes the Python worker submission and reply. Both peers run in process.
"""

import argparse
import json
import os
import platform
import sys
from contextlib import ExitStack
from functools import partial
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
BINDING = HERE.parents[1] / "bindings/python"
sys.path[:0] = [str(HERE), str(BINDING)]
import run
from run import READERS, canonical, digest, require

CASES = ("linked_77x2", "numeric_4843x4")
ROUNDS = 8
# The published timing digest commits to the original runner, Python
# binding, quality report, full schedule, durations and derived medians.
ARCHIVE_050 = "03c1a37a5262ab2311a78407a7e2a50031dd06e35796f3bdccb478b7129cdd30"
CLIENT = BINDING / "blood_spider/__init__.py"


def order(i):
    # Reverse the page order on the second pass through all reader rotations.
    pages = CASES if (i + i // len(READERS)) % 2 == 0 else CASES[::-1]
    shift = i % len(READERS)
    return [(key, name) for key in pages for name in READERS[shift:] + READERS[:shift]]


def check(name, reply, expected):
    if name in run.PEERS:
        md = reply
    else:
        result, = reply
        require(result.ok and result.error is None, "Spider failed")
        md = result.value
    require(expected["status"] == "ok" and isinstance(md, str) and md.strip()
            and digest(md) == expected["markdown_sha256"], f"{name} output drift")


def report(quality, env, rounds):
    require(env.keys() == {"python", "platform", "cpus"} and env["python"] and env["platform"],
            "invalid environment")
    cpus = env["cpus"]
    require(cpus is None or (cpus and all(type(c) is int and c >= 0 for c in cpus)
                             and cpus == sorted(set(cpus))), "invalid CPU affinity")
    require(len(rounds) == ROUNDS, "wrong round count")
    samples = {key: {name: [] for name in READERS} for key in CASES}
    for i, batch in enumerate(rounds):
        require([(key, name) for key, name, _ in batch] == order(i), "wrong conversion order")
        for key, name, ns in batch:
            require(quality["rows"][key][name]["status"] == "ok", "failed reference")
            require(type(ns) is int and ns > 0, "invalid duration")
            samples[key][name].append(ns)
    medians = {key: {name: median(values) / 1e6 for name, values in readers.items()}
               for key, readers in samples.items()}
    body = dict(quality_sha256=quality["report_sha256"], runner_sha256=digest(Path(__file__).read_bytes()),
                client_sha256=digest(CLIENT.read_bytes()), environment=env, warmups=1,
                rounds_ns=rounds, median_ms=medians)
    return {**body, "timing_sha256": digest(canonical(body))}


def measure(quality, pages, binaries):
    import blood_spider
    from trafilatura import extract

    require(Path(blood_spider.__file__).resolve() == CLIENT, "unexpected Python binding")
    require(version("trafilatura") == run.PACKAGES["trafilatura"]
            and version("lxml") == run.PACKAGES["lxml"], "wrong peer dependencies")
    env = dict(python=platform.python_version(), platform=platform.platform(),
               cpus=sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None)
    rounds = []
    with ExitStack() as stack:
        readers = {name: partial(extract, **options) for name, options in run.PEERS.items()}
        for name, path in binaries.items():
            binary = path.resolve(strict=True)
            require(digest(binary.read_bytes()) == quality["builds"][name]["sha256"], "wrong binary")
            session = blood_spider.Spider(binary).prose_session(markdown=True, large_file=True)
            readers[name] = stack.enter_context(session).prose_many
        for i in range(-1, ROUNDS):
            batch = []
            for key, name in order(i):
                read = readers[name]
                html = pages[key].html
                source = html if name in run.PEERS else [html]
                if i < 0:
                    check(name, read(source), quality["rows"][key][name])
                    continue
                start = perf_counter_ns()
                reply = read(source)
                elapsed = perf_counter_ns() - start
                check(name, reply, quality["rows"][key][name])
                del reply
                batch.append([key, name, elapsed])
            if i >= 0:
                rounds.append(batch)
    return report(quality, env, rounds)


def verify(quality, saved):
    expected = report(quality, saved["environment"], saved["rounds_ns"])
    if saved.get("timing_sha256") == ARCHIVE_050:
        # Rebuild the historical record with its actual source identities.
        # Check the pin again after deriving every measurement from the rows.
        del expected["timing_sha256"]
        for name in ("runner_sha256", "client_sha256"):
            expected[name] = saved.get(name)
        expected["timing_sha256"] = digest(canonical(expected))
    require(canonical(saved) == canonical(expected), "timing report changed")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--quality", type=Path, required=True)
    cli.add_argument("--before", type=Path)
    cli.add_argument("--after", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--measure", type=Path)
    mode.add_argument("--verify", type=Path)
    args = cli.parse_args()
    pages = run.fixtures()
    quality = run.verify(args.quality, pages)
    if args.verify:
        result = json.loads(args.verify.read_bytes(), object_pairs_hook=run.unique)
        verify(quality, result)
    else:
        if not args.before or not args.after or args.measure.exists():
            cli.error("use --before and --after with a new --measure path")
        result = measure(quality, pages, {"before": args.before, "after": args.after})
        with args.measure.open("x", encoding="utf-8") as out:
            json.dump(result, out)
            out.write("\n")
    print(json.dumps(result["median_ms"], indent=2))


if __name__ == "__main__":
    main()
