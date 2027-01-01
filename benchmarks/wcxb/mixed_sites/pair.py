"""Time Spider 0.66 and 0.67 on the archived WCXB development pages.

Use --measure NEW --before BIN66 --after BIN67 --wcxb REPO on one Linux CPU.
Use python3 -IBS pair.py --verify NEW offline with only the standard library.
Each worker receives a full warmup, then the same page order as its partner
in each timed round. Time covers each request through the final reply byte.
PSS is retained worker memory sampled after each pass.
"""

import argparse
import json
import os
import platform
import signal
import subprocess
import sys
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from wcxb.mixed_sites import development as dev
from webmain.run import digest, require

c = dev.c
READERS = ("0.66", "0.67")
ROUNDS = 12


def archive():
    data, prior = dev.baseline()
    plan = c.read(HERE / "freeze.json")
    raw = (HERE / "development.json").read_bytes()
    saved = json.loads(raw, object_pairs_hook=c.ex.unique)
    dev.verify(saved, data["retained"], prior)
    identity = dict(script_sha256=digest(Path(__file__).read_bytes()), development_sha256=digest(raw),
                    baseline_sha256=dev.FIRST, freeze_sha256=dev.FREEZE, python=plan["python"],
                    flags=c.FLAGS, rounds=ROUNDS, versions=[plan["spider"], dev.CANDIDATE],
                    binary_sha256=[c.BINARY, saved["identity"]["binary_sha256"]])
    before = prior["spider"]
    expected = {name: {k: row[3:] for k, row in rows.items()}
                for name, rows in zip(READERS, (before, before | saved["changes"]), strict=True)}
    return data, identity, expected


def schedule(keys):
    # Extend the original four-round hash ordering, alternating the first worker.
    yield sorted(keys), READERS
    for i in range(ROUNDS):
        yield sorted(keys, key=lambda k: digest(f"{i}/{k}")), READERS if i % 2 == 0 else READERS[::-1]


def observe(workers, requests, expected):
    passes = []
    for i, (order, pair) in enumerate(schedule(requests)):
        observations = []
        for name in pair:
            proc = workers[name]
            ns, kib, out = c.run_pass(proc, order, requests)
            stamps = {k: [status, digest(text)] for k, (status, text) in out.items()}
            require(stamps == expected[name], f"Spider {name} output drift on pass {i}")
            if not i:
                proc.expected_exit = int(any(s != "ok" for s, _ in out.values()))
            observations.append([name, ns if i else None, kib, c.commitment(order, stamps)])
            del out
        passes.append(observations)
        print(f"Completed pair {i}/{ROUNDS}" if i else "Completed warmup", file=sys.stderr, flush=True)
    return passes


def summarize(report, identity, expected):
    require(set(report) == {"identity", "platform", "cpus", "passes"} and
            c.ex.commitment(report["identity"]) == c.ex.commitment(identity), "changed protocol or inputs")
    cpus = report["cpus"]
    require(report["platform"].startswith("Linux-") and len(cpus) == 1 and type(cpus[0]) is int
            and cpus[0] >= 0, "expected one Linux CPU")
    times, memory = ({r: [] for r in READERS}, {r: [] for r in READERS})
    keys = expected["0.66"].keys()
    for i, ((order, pair), rows) in enumerate(zip(schedule(keys), report["passes"], strict=True)):
        for name, (reader, ns, kib, sha) in zip(pair, rows, strict=True):
            require(reader == name and sha == c.commitment(order, expected[name]), "reader or output drift")
            require(type(kib) is int and kib > 0, "invalid retained PSS")
            if not i:
                require(ns is None, "timed warmup")
                continue
            require(type(ns) is int and ns > 0, "invalid elapsed time")
            times[name].append(ns)
            memory[name].append(kib)
    readers = {r: dict(median_wall_ns=median(times[r]), pages_s=len(keys)*1e9/median(times[r]),
                       median_retained_pss_kib=median(memory[r])) for r in READERS}
    ratios = [b / a for a, b in zip(times["0.66"], times["0.67"], strict=True)]
    return dict(pages=len(keys), rounds=ROUNDS, readers=readers,
                median_paired_067_ns_over_066_ns=median(ratios),
                paired_ratio_range=[min(ratios), max(ratios)],
                faster_067=sum(r < 1 for r in ratios), ties=ratios.count(1),
                observations_sha256=c.ex.commitment(report))


def verify(saved, identity, expected):
    report = saved.copy()
    recorded = report.pop("summary")
    summary = summarize(report, identity, expected)
    require(c.ex.commitment(summary) == c.ex.commitment(recorded), "summary drift")
    return summary


def measure(binaries, repo, data, identity, expected):
    from wcxb.mixed_sites import screen

    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    cpus = sorted(os.sched_getaffinity(0))
    require(platform.python_version() == identity["python"], "wrong Python version")
    for binary, sha, version in zip(binaries, identity["binary_sha256"], identity["versions"], strict=True):
        require(digest(binary.read_bytes()) == sha, f"wrong {version} digest")
        require(subprocess.check_output([binary, "--version"], text=True, timeout=10).strip() == version,
                f"expected {version}")
    requests, _ = c.frames(screen.inputs(repo, data), data["retained"])
    previous = signal.signal(signal.SIGALRM, c.eff.expired)
    try:
        with (c.eff.worker([binaries[0], *c.FLAGS]) as before,
              c.eff.worker([binaries[1], *c.FLAGS]) as after):
            passes = observe(dict(zip(READERS, (before, after), strict=True)), requests, expected)
    finally:
        signal.signal(signal.SIGALRM, previous)
    require([digest(b.read_bytes()) for b in binaries] == identity["binary_sha256"]
            and sorted(os.sched_getaffinity(0)) == cpus and archive() == (data, identity, expected),
            "binary, CPU or archive changed")
    return dict(identity=identity, platform=platform.platform(), cpus=cpus, passes=passes)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--measure", type=Path)
    mode.add_argument("--verify", type=Path)
    for name in ("before", "after", "wcxb"):
        cli.add_argument("--" + name, type=Path)
    args = cli.parse_args()
    if any(bool(arg) != bool(args.measure) for arg in (args.before, args.after, args.wcxb)):
        cli.error("supply --before, --after and --wcxb only with --measure")
    if args.measure and args.measure.exists():
        cli.error("use a new report path")
    data, identity, expected = archive()
    if args.measure:
        binaries = [p.resolve(strict=True) for p in (args.before, args.after)]
        report = measure(binaries, args.wcxb, data, identity, expected)
        summary = summarize(report, identity, expected)
        c.save(args.measure, dict(report, summary=summary))
    else:
        summary = verify(c.read(args.verify), identity, expected)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
