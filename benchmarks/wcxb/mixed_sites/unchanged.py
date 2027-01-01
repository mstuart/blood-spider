"""Time two Spider builds that must both reproduce the archived 0.67 Markdown.

Use --measure NEW --before BIN67 --after BIN68 --wcxb REPO on one Linux CPU.
Use python3 -IBS unchanged.py --verify NEW to check a report offline.
Either mode accepts --after-sha256 to require a specific candidate build.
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
from wcxb.mixed_sites import pair
from webmain.run import digest, require

c = pair.c
READERS = ("0.67", "0.68")
DEVELOPMENT = "561d10617834e9e970bc1ce08707ccf74346cddefbcc78c1d2efc94d19c0e716"
PROTOCOL = "bbb4cb5c45ad8cc84e9ab8963f9eb2cc0b6cd6b43407d37fd81a1ab642b31193"


def archive(candidate):
    # pair.archive checks the original freeze, source files and both score
    # reports, then expands the archived patch into per-page output stamps.
    data, prior, expected = pair.archive()
    require(prior["development_sha256"] == DEVELOPMENT and prior["script_sha256"] == PROTOCOL
            and prior["versions"][1] == "spider 0.67.0" and len(expected["0.67"]) == 253,
            "changed 0.67 archive or timing protocol")
    require(isinstance(candidate, str) and c.ex.SHA.fullmatch(candidate)
            and candidate not in prior["binary_sha256"], "invalid 0.68 digest")
    identity = dict(prior, script_sha256=digest(Path(__file__).read_bytes()), pair_sha256=PROTOCOL,
                    versions=["spider 0.67.0", "spider 0.68.0"],
                    binary_sha256=[prior["binary_sha256"][1], candidate])
    return data, identity, expected["0.67"]


def schedule(keys):
    # Keep the original page orders and starting positions, relabeling only the two slots.
    labels = dict(zip(pair.READERS, READERS, strict=True))
    for order, slots in pair.schedule(keys):
        yield order, tuple(labels[s] for s in slots)


def observe(workers, requests, expected):
    passes = []
    for i, (order, readers) in enumerate(schedule(requests)):
        rows = []
        for name in readers:
            proc = workers[name]
            ns, kib, out = c.run_pass(proc, order, requests)
            stamps = {k: [status, digest(text)] for k, (status, text) in out.items()}
            require(stamps == expected, f"Spider {name} differs from 0.67 archive on pass {i}")
            if not i:
                proc.expected_exit = int(any(s != "ok" for s, _ in out.values()))
            rows.append([name, ns if i else None, kib, c.commitment(order, stamps)])
            del out
        passes.append(rows)
        print(f"Completed pair {i}/{pair.ROUNDS}" if i else "Completed warmup", file=sys.stderr, flush=True)
    return passes


def summarize(report, identity, expected):
    require(set(report) == {"identity", "platform", "cpus", "passes"} and
            c.ex.commitment(report["identity"]) == c.ex.commitment(identity), "changed protocol or inputs")
    cpus = report["cpus"]
    require(report["platform"].startswith("Linux-") and len(cpus) == 1 and type(cpus[0]) is int
            and cpus[0] >= 0, "expected one Linux CPU")
    times, memory = ({r: [] for r in READERS}, {r: [] for r in READERS})
    for i, ((order, readers), rows) in enumerate(zip(schedule(expected), report["passes"], strict=True)):
        checksum = c.commitment(order, expected)
        for name, (reader, ns, kib, sha) in zip(readers, rows, strict=True):
            require(reader == name and sha == checksum, "reader or output drift")
            require(type(kib) is int and kib > 0, "invalid retained PSS")
            if not i:
                require(ns is None, "timed warmup")
                continue
            require(type(ns) is int and ns > 0, "invalid elapsed time")
            times[name].append(ns)
            memory[name].append(kib)
    stats = {r: dict(median_wall_ns=median(times[r]), pages_s=len(expected)*1e9/median(times[r]),
                     median_retained_pss_kib=median(memory[r])) for r in READERS}
    ratios = [b / a for a, b in zip(times["0.67"], times["0.68"], strict=True)]
    return dict(pages=len(expected), rounds=pair.ROUNDS, readers=stats,
                median_paired_068_ns_over_067_ns=median(ratios),
                paired_ratio_range=[min(ratios), max(ratios)],
                faster_068=sum(r < 1 for r in ratios), ties=ratios.count(1),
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
            and sorted(os.sched_getaffinity(0)) == cpus
            and archive(identity["binary_sha256"][1]) == (data, identity, expected),
            "binary, CPU or archive changed")
    return dict(identity=identity, platform=platform.platform(), cpus=cpus, passes=passes)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--measure", type=Path)
    mode.add_argument("--verify", type=Path)
    cli.add_argument("--after-sha256")
    for name in ("before", "after", "wcxb"):
        cli.add_argument("--" + name, type=Path)
    args = cli.parse_args()
    if any(bool(arg) != bool(args.measure) for arg in (args.before, args.after, args.wcxb)):
        cli.error("supply --before, --after and --wcxb only with --measure")
    if args.measure:
        if args.measure.exists():
            cli.error("use a new report path")
        binaries = [p.resolve(strict=True) for p in (args.before, args.after)]
        candidate = digest(binaries[1].read_bytes())
    else:
        saved = c.read(args.verify)
        candidate = saved["identity"]["binary_sha256"][1]
    require(args.after_sha256 is None or args.after_sha256 == candidate, "unexpected 0.68 build")
    data, identity, expected = archive(candidate)
    if args.measure:
        report = measure(binaries, args.wcxb, data, identity, expected)
        summary = summarize(report, identity, expected)
        c.save(args.measure, dict(report, summary=summary))
    else:
        summary = verify(saved, identity, expected)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
