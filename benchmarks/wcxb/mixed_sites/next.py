"""Compare Spider 0.70 and a candidate with Trafilatura on two known WCXB cohorts.

Pin --measure OUTPUT --before BIN70 --after CANDIDATE --wcxb REPO to one Linux
CPU. Use --verify OUTPUT offline. Both modes require --after-sha256 SHA and
--version VERSION matching the candidate, including before the version bump.
"""

import argparse
import json
import os
import platform
import signal
import subprocess
import sys
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path("benchmarks").resolve()))
from wcxb.mixed_sites import focus69, focus70
from webmain.run import digest, require

c, transfer = focus69.c, focus69.transfer
BEFORE = "7c93d5d1265981f6bae3432dda66d6689438f5e1a714ede3c1a781cfb41e66e9"
PRIOR = "43ba72dc78f0cc50605a61d0cacaf748b49ffbf43264886151479f415083ac79"
VERSIONS = ("0.70.0", "0.71.0")


def summarize(report, info, sources):
    summary = focus69.summarize(report, info, sources)
    require(all(not group["changes"][name] for group in report["groups"].values()
                for name in ("before", "trafilatura")), "baseline or peer output drift")
    return summary


def archive():
    path = Path(__file__).with_name("focus70.json")
    require(digest(path.read_bytes()) == PRIOR, "changed 0.70 archive")
    report = c.read(path)
    saved = report.pop("summary")
    sources = focus70.archive()
    summary = summarize(report, focus70.identity(BEFORE), sources)
    require(c.ex.commitment(saved) == c.ex.commitment(summary), "wrong 0.70 observations")
    for group, (_, rows) in sources.items():
        rows["spider"].update(report["groups"][group]["changes"]["after"])
    return sources


def identity(after, candidate_version):
    require(c.ex.SHA.fullmatch(after) and after != BEFORE, "wrong candidate digest")
    require(candidate_version in VERSIONS, "wrong candidate version")
    info = focus70.identity(BEFORE)
    info.update(versions=dict(before="spider 0.70.0", after=f"spider {candidate_version}"),
                binary_sha256=dict(before=BEFORE, after=after))
    info["archives"]["focus69"] = info["archives"]["prior"]
    info["archives"]["prior"] = PRIOR
    info["sources"][Path(__file__).name] = digest(Path(__file__).read_bytes())
    return info


def measure(binaries, repo, info, sources):
    from wcxb.mixed_sites import screen

    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    cpu = next(iter(os.sched_getaffinity(0)))
    require(platform.python_version() == info["python"] and all(version(k) == v for k, v in c.PACKAGES.items()),
            "wrong Python or packages")
    for name, binary in binaries.items():
        require(digest(binary.read_bytes()) == info["binary_sha256"][name]
                and subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
                == info["versions"][name], f"wrong {name} binary")
    commands = {k: [v, *c.FLAGS] for k, v in binaries.items()}
    commands["trafilatura"] = [sys.executable, "-IB", c.__file__, "--peer"]
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    groups = {}
    for group, (data, prior) in sources.items():
        print(group, file=sys.stderr, flush=True)
        cohort = data["retained"]
        inputs = screen.inputs(repo, data) if group == "mixed_sites" else transfer.inputs(repo, cohort)
        requests, refs = c.frames(inputs, cohort)
        with ExitStack() as stack:
            old = signal.signal(signal.SIGALRM, c.eff.expired)
            stack.callback(signal.signal, signal.SIGALRM, old)
            workers = {k: stack.enter_context(c.eff.worker(cmd)) for k, cmd in commands.items()}
            groups[group] = focus69.observe(workers, requests, refs, prior, c.engine())
    require({k: digest(v.read_bytes()) for k, v in binaries.items()} == info["binary_sha256"]
            and os.sched_getaffinity(0) == {cpu} and archive() == sources, "build, CPU or inputs changed")
    return dict(identity=info, platform=platform.platform(), cpu=cpu, groups=groups)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--measure", type=Path)
    action.add_argument("--verify", type=Path)
    cli.add_argument("--after-sha256", required=True)
    cli.add_argument("--version", choices=VERSIONS, required=True)
    for name in ("before", "after", "wcxb"):
        cli.add_argument("--" + name, type=Path)
    args = cli.parse_args()
    if any(bool(v) != bool(args.measure) for v in (args.before, args.after, args.wcxb)):
        cli.error("provide --before, --after and --wcxb only for --measure")
    info = identity(args.after_sha256, args.version)
    if args.measure:
        if args.measure.exists():
            cli.error("use a new report path")
        binaries = {k: getattr(args, k).resolve(strict=True) for k in info["versions"]}
    else:
        report = c.read(args.verify)
        saved = report.pop("summary")
    sources = archive()
    if args.measure:
        report = measure(binaries, args.wcxb, info, sources)
    summary = summarize(report, identity(args.after_sha256, args.version), sources)
    if args.measure:
        c.save(args.measure, dict(report, summary=summary))
    else:
        require(c.ex.commitment(saved) == c.ex.commitment(summary), "summary drift")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
