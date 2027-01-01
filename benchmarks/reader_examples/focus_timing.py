"""Compare three focus readers without a Python reader between passes."""

import argparse
from contextlib import ExitStack
from itertools import permutations
import json
import os
from pathlib import Path
import platform
import signal
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paired
from wcxb.mixed_sites import next as mixed
from webmain.run import digest, require

PINS = {"baseline": mixed.BEFORE, "previous": paired.PIN,
        "guides": "74883b3cbb6ffc43cbd1b13925b26492ec1aa0935cbdd8911396cfb19e304edd"}
NAMES = tuple(PINS)
ORDERS = list(permutations(NAMES)) * 2


def schedule(keys):
    yield sorted(keys), NAMES
    for i, order in enumerate(ORDERS):
        yield sorted(keys, key=lambda k: digest(f"{i}/{k}")), order


def expected(name, prior, latest):
    rows = prior["spider"]
    before = paired.prior("mixed")["groups"][name]["changes"]["after"]
    observed = {"baseline": rows, "previous": rows | before, "guides": rows | latest}
    return {k: paired.checksum({key: v[3:] for key, v in data.items()})
            for k, data in observed.items()}


def measure(repo, binaries, sources):
    from wcxb.mixed_sites import screen

    affinity = os.sched_getaffinity(0)
    require(len(affinity) == 1, "pin all workers to one CPU")
    require(platform.python_version() == "3.12.14", "wrong Python")
    result = {}
    c = mixed.c
    for group, (data, _) in sources.items():
        cohort = data["retained"]
        inputs = screen.inputs(repo, data) if group == "mixed_sites" else mixed.transfer.inputs(repo, cohort)
        requests, _ = c.frames(inputs, cohort)
        passes = []
        with ExitStack() as stack:
            old = signal.signal(signal.SIGALRM, c.eff.expired)
            stack.callback(signal.signal, signal.SIGALRM, old)
            workers = {key: stack.enter_context(c.eff.worker([binary, *c.FLAGS]))
                       for key, binary in binaries.items()}
            for i, (order, readers) in enumerate(schedule(requests)):
                for key in readers:
                    proc = workers[key]
                    ns, kib, out = c.run_pass(proc, order, requests)
                    if not i:
                        proc.expected_exit = int(any(status != "ok" for status, _ in out.values()))
                    stamps = {k: [status, digest(text)] for k, (status, text) in out.items()}
                    passes.append([key, ns, kib, paired.checksum(stamps)])
        result[group] = passes
        print("Measured", group, file=sys.stderr, flush=True)
    require(os.sched_getaffinity(0) == affinity, "affinity changed")
    return dict(pins=PINS, cpu=next(iter(affinity)), groups=result)


def verify(report, sources, changes):
    require(report["pins"] == PINS and type(report["cpu"]) is int and report["cpu"] >= 0, "wrong run")
    require(set(report["groups"]) == set(changes) == set(sources), "missing sample")
    for group, (data, prior) in sources.items():
        stamps = expected(group, prior, changes[group])
        passes = report["groups"][group]
        samples = {name: [] for name in NAMES}
        memory = {name: [] for name in NAMES}
        require(len(passes) == (1 + len(ORDERS)) * len(NAMES), "incomplete run")
        rows = iter(passes)
        for i, (_, order) in enumerate(schedule(data["retained"])):
            for key in order:
                who, elapsed, kib, stamp = next(rows)
                require(key == who and stamp == stamps[key], "changed order, status or answer")
                require(all(type(x) is int and x > 0 for x in (elapsed, kib)), "invalid measurement")
                if i:
                    samples[key].append(elapsed)
                    memory[key].append(kib)
        for key, times in samples.items():
            ratios = [a / b for a, b in zip(samples["guides"], times, strict=True)]
            print(group, key, "pages/s", round(1e9 * len(data["retained"]) / median(times), 1),
                  "MiB", round(median(memory[key]) / 1024, 1), "guides/time", round(median(ratios), 4),
                  "guides faster", sum(x < 1 for x in ratios))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--measure", type=Path, help="new output file")
    cli.add_argument("--wcxb", type=Path)
    cli.add_argument("--readers", type=Path, nargs=3, metavar=("BASE", "PREVIOUS", "GUIDES"))
    args = cli.parse_args()
    if any(bool(v) != bool(args.measure) for v in (args.wcxb, args.readers)):
        cli.error("--measure requires --wcxb and --readers")
    sources = mixed.archive()
    if args.measure:
        binaries = dict(zip(NAMES, [p.resolve(strict=True) for p in args.readers], strict=True))
        require({k: digest(v.read_bytes()) for k, v in binaries.items()} == PINS, "wrong executables")
        report = measure(args.wcxb, binaries, sources)
        require({k: digest(v.read_bytes()) for k, v in binaries.items()} == PINS, "executables changed")
    else:
        report = paired.load(HERE / "focus_timing.json")
    changes = paired.load(HERE / "guides.json")["mixed"]["changes"]
    verify(report, sources, changes)
    if args.measure:
        with args.measure.open("x", encoding="utf-8") as stream:
            print(json.dumps(report, separators=(",", ":")), file=stream)


if __name__ == "__main__":
    main()
