"""Compare three focus readers without a Python reader between passes."""

import argparse
import json
import os
import platform
import signal
import sys
from contextlib import ExitStack
from itertools import permutations
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paired
from wcxb.mixed_sites import next as mixed
from webmain.run import digest, require

PINS = {"baseline": mixed.BEFORE, "previous": paired.PIN,
        "guides": "74883b3cbb6ffc43cbd1b13925b26492ec1aa0935cbdd8911396cfb19e304edd"}
CARDS = {"guides": PINS["guides"],
         "grids": "2dd433ae5712a054fbe9f282421ee15b11e5b83d76ead9a0f3561aa1b2f77406",
         "labels": "1b7eea66da794ee1acdc0547d29ccb5e9b50076337c9010d5656d5eedec47e9a"}
TERMS = {"baseline": PINS["baseline"], "labels": CARDS["labels"],
         "terms": "4586be31bd203156c3b94c910e2d299634da6ac94446cc02fc89ac81555c9abf"}
SUPPLEMENTS = {"baseline": PINS["baseline"], "terms": TERMS["terms"],
               "supplements": "d2abb3334b2eff51bebc9b4a426499743f3da244ac91c474cb464ecf1dc56af3"}

PANELS = {"baseline": PINS["baseline"], "supplements": SUPPLEMENTS["supplements"],
          "panels": "168886620471009176a9afae28293b9becbed40940d7d2b0569f92005a13323a"}
LAYOUTS = {"baseline": PINS["baseline"], "panels": PANELS["panels"],
           "layouts": "ad9ed82826e4566538c796409a5062c025761828159ec3830a1538fed3d161f0"}

CREDITS = {"baseline": PINS["baseline"], "layouts": LAYOUTS["layouts"],
           "credits": "3ed8dd1b168208bb8ce1854a74fdf0e10047199289305542ab10def57353b1dd"}


def schedule(keys, pins):
    yield sorted(keys), tuple(pins)
    for i, order in enumerate(list(permutations(pins)) * 2):
        yield sorted(keys, key=lambda k: digest(f"{i}/{k}")), order


def expected(name, prior, pins):
    stamps = {}
    for reader, pin in pins.items():
        rows = prior["spider"]
        if reader == "previous":
            rows = rows | paired.prior("mixed")["groups"][name]["changes"]["after"]
        elif reader != "baseline":
            record = paired.load(HERE / f"{reader}.json")
            require(record["spider"] == pin, "wrong reference build")
            rows = rows | record["mixed"]["changes"][name]
        stamps[reader] = paired.checksum({key: v[3:] for key, v in rows.items()})
    return stamps


def measure(repo, binaries, sources, pins):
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
            for i, (order, readers) in enumerate(schedule(requests, pins)):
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
    return {"pins": pins, "cpu": next(iter(affinity)), "groups": result}


def verify(report, sources, pins):
    require(report["pins"] == pins and type(report["cpu"]) is int and report["cpu"] >= 0, "wrong run")
    require(set(report["groups"]) == set(sources), "missing sample")
    latest = next(reversed(pins))
    for group, (data, prior) in sources.items():
        stamps = expected(group, prior, pins)
        passes = report["groups"][group]
        samples = {name: [] for name in pins}
        memory = {name: [] for name in pins}
        require(len(passes) == sum(len(order) for _, order in schedule((), pins)), "incomplete run")
        rows = iter(passes)
        for i, (_, order) in enumerate(schedule(data["retained"], pins)):
            for key in order:
                who, elapsed, kib, stamp = next(rows)
                require(key == who and stamp == stamps[key], "changed order, status or answer")
                require(all(type(x) is int and x > 0 for x in (elapsed, kib)), "invalid measurement")
                if i:
                    samples[key].append(elapsed)
                    memory[key].append(kib)
        for key, times in samples.items():
            ratios = [a / b for a, b in zip(samples[latest], times, strict=True)]
            print(group, key, "pages/s", round(1e9 * len(data["retained"]) / median(times), 1),
                  "MiB", round(median(memory[key]) / 1024, 1), f"{latest}/time", round(median(ratios), 4),
                  f"{latest} faster", sum(x < 1 for x in ratios))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--measure", type=Path, help="new output file")
    cli.add_argument("--wcxb", type=Path)
    cli.add_argument("--readers", type=Path, nargs=3, metavar=("FIRST", "SECOND", "THIRD"))
    runs = cli.add_mutually_exclusive_group()
    runs.add_argument("--cards", action="store_const", dest="study", const=(CARDS, "card_timing.json"),
                      help="compare guides, grids and labels")
    runs.add_argument("--terms", action="store_const", dest="study", const=(TERMS, "term_timing.json"),
                      help="compare the release, labels and terms")
    runs.add_argument("--supplements", action="store_const", dest="study",
                      const=(SUPPLEMENTS, "supplement_repeat.json"),
                      help="compare the release, terms and supplement readers")
    runs.add_argument("--panels", action="store_const", dest="study", const=(PANELS, "panel_repeat.json"),
                      help="compare the release, supplement reader and revised card labels")
    runs.add_argument("--layouts", action="store_const", dest="study", const=(LAYOUTS, "layout_timing.json"),
                      help="compare the release, panels and layouts")
    runs.add_argument("--credits", action="store_const", dest="study", const=(CREDITS, "credit_timing.json"),
                      help="compare the release, layouts and header credits")
    cli.set_defaults(study=(PINS, "focus_timing.json"))
    args = cli.parse_args()
    if any(bool(v) != bool(args.measure) for v in (args.wcxb, args.readers)):
        cli.error("--measure requires --wcxb and --readers")
    pins, record = args.study
    sources = mixed.archive()
    if args.measure:
        binaries = dict(zip(pins, [p.resolve(strict=True) for p in args.readers], strict=True))
        require({k: digest(v.read_bytes()) for k, v in binaries.items()} == pins, "wrong executables")
        report = measure(args.wcxb, binaries, sources, pins)
        require({k: digest(v.read_bytes()) for k, v in binaries.items()} == pins, "executables changed")
    else:
        if pins in (SUPPLEMENTS, PANELS):
            print("First comparison")
            first = "panel_timing.json" if pins == PANELS else "supplement_timing.json"
            verify(paired.load(HERE / first), sources, pins)
            print("Repeat")
        if pins == PANELS:
            verify(paired.load(HERE / record), sources, pins)
            print("After the other readers stopped")
            record = "panel_quiet.json"
        report = paired.load(HERE / record)
    verify(report, sources, pins)
    if args.measure:
        with args.measure.open("x", encoding="utf-8") as stream:
            print(json.dumps(report, separators=(",", ":")), file=stream)


if __name__ == "__main__":
    main()
