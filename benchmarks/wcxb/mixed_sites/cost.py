"""Compare Spider 0.68 and Trafilatura on the 253 WCXB development pages.

Use --measure NEW --spider BIN68 --wcxb REPO on one Linux CPU.
Use python3 -IBS cost.py --verify NEW to recompute the report offline.
Both modes accept --after-sha256 to pin the build used in unchanged.py.
"""

import argparse
import json
import os
import platform
import signal
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from wcxb.mixed_sites import development as dev
from wcxb.mixed_sites.unchanged import DEVELOPMENT
from webmain.run import digest, require

c = dev.c


def archive(candidate):
    data, rows = dev.baseline()
    raw = (HERE / "development.json").read_bytes()
    require(digest(raw) == DEVELOPMENT and len(data["retained"]) == 253, "changed 0.67 archive")
    saved = json.loads(raw, object_pairs_hook=c.ex.unique)
    dev.verify(saved, data["retained"], rows)
    require(isinstance(candidate, str) and c.ex.SHA.fullmatch(candidate)
            and candidate not in (c.BINARY, saved["identity"]["binary_sha256"]), "invalid 0.68 digest")
    identity = dict(spider="spider 0.68.0", binary_sha256=candidate, script_sha256=digest(Path(__file__).read_bytes()),
                    development_sha256=DEVELOPMENT, baseline_sha256=dev.FIRST, freeze_sha256=dev.FREEZE,
                    python=c.read(HERE / "freeze.json")["python"], trafilatura=c.PACKAGES["trafilatura"],
                    flags=c.FLAGS, rounds=c.eff.ROUNDS)
    return data, identity, dict(rows, spider=rows["spider"] | saved["changes"])


def summarize(report, identity, cohort, rows):
    require(set(report) == {"identity", "platform", "cpus", "passes"} and
            c.ex.commitment(report["identity"]) == c.ex.commitment(identity), "changed protocol or inputs")
    # Restore both archived score tables and check each ordered pass against them.
    sha = c.ex.commitment(identity)
    expanded = dict(platform=report["platform"], cpus=report["cpus"], passes=report["passes"],
                    rows=rows, freeze_sha256=sha)
    return c.summarize(expanded, cohort, sha)


def verify(saved, identity, cohort, rows):
    report = saved.copy()
    recorded = report.pop("summary")
    summary = summarize(report, identity, cohort, rows)
    require(c.ex.commitment(summary) == c.ex.commitment(recorded), "summary drift")
    return summary


def observe(workers, requests, refs, rows, md):
    # The development observer checks the peer and both workers' stability.
    # Here even a single change from the expanded 0.67 table invalidates the run.
    changes, passes = dev.observe(workers, requests, refs, rows, md)
    require(not changes, "Spider differs from 0.67 archive")
    return passes


def measure(binary, repo, data, identity, rows):
    from wcxb.mixed_sites import screen

    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    cpus = sorted(os.sched_getaffinity(0))
    require(platform.python_version() == identity["python"], "wrong Python")
    for package, pin in c.PACKAGES.items():
        require(version(package) == pin, f"expected {package}=={pin}")
    require(digest(binary.read_bytes()) == identity["binary_sha256"], "wrong Spider digest")
    require(subprocess.check_output([binary, "--version"], text=True, timeout=10).strip() == identity["spider"],
            "wrong Spider release")
    requests, refs = c.frames(screen.inputs(repo, data), data["retained"])
    md = c.engine()
    previous = signal.signal(signal.SIGALRM, c.eff.expired)
    try:
        with (c.eff.worker([binary, *c.FLAGS]) as spider,
              c.eff.worker([sys.executable, "-IB", c.__file__, "--peer"]) as peer):
            passes = observe(dict(spider=spider, trafilatura=peer), requests, refs, rows, md)
    finally:
        signal.signal(signal.SIGALRM, previous)
    require(sorted(os.sched_getaffinity(0)) == cpus and archive(digest(binary.read_bytes())) == (data, identity, rows),
            "binary, CPU or archive changed")
    return dict(identity=identity, platform=platform.platform(), cpus=cpus, passes=passes)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--measure", type=Path)
    mode.add_argument("--verify", type=Path)
    cli.add_argument("--spider", type=Path)
    cli.add_argument("--wcxb", type=Path)
    cli.add_argument("--after-sha256")
    args = cli.parse_args()
    if any(bool(arg) != bool(args.measure) for arg in (args.spider, args.wcxb)):
        cli.error("supply --spider and --wcxb only with --measure")
    if args.measure:
        if args.measure.exists():
            cli.error("use a new report path")
        binary = args.spider.resolve(strict=True)
        candidate = digest(binary.read_bytes())
    else:
        saved = c.read(args.verify)
        candidate = saved["identity"]["binary_sha256"]
    require(args.after_sha256 is None or args.after_sha256 == candidate, "unexpected 0.68 build")
    data, identity, rows = archive(candidate)
    if args.measure:
        report = measure(binary, args.wcxb, data, identity, rows)
        summary = summarize(report, identity, data["retained"], rows)
        c.save(args.measure, dict(report, summary=summary))
    else:
        summary = verify(saved, identity, data["retained"], rows)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
