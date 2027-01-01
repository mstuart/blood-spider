"""Compare Spider 0.69 and 0.70 with Trafilatura on two known mixed cohorts.

Pin --measure OUTPUT --before BIN69 --after BIN70 --wcxb REPO to one Linux CPU.
Verify a saved result with --verify OUTPUT. Pass --after-sha256 in both modes.
Reuse the 0.69 scoring and timing code without modifying the frozen study.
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
from wcxb.mixed_sites import focus69 as prev
from webmain.run import digest, require

c, transfer = prev.c, prev.transfer
BEFORE = "ba304765401698fce3ccaa1a2cb57c57a5bf8b7ca6b61f0dc1fa5742cd6bc35e"
PRIOR = "3573456c0107f0e02f8c2a1d168bc05deb2d75b06335962bed3ab9ed646b38ac"
VERSIONS = dict(before="spider 0.69.0", after="spider 0.70.0")


def archive():
    path = Path(__file__).with_name("focus69.json")
    require(digest(path.read_bytes()) == PRIOR, "changed 0.69 archive")
    saved = c.read(path)
    sources = prev.archive()
    summary = saved.pop("summary")
    require(c.ex.commitment(summary) == c.ex.commitment(prev.summarize(saved, prev.identity(BEFORE), sources)),
            "wrong prior observations")
    for group, (_, rows) in sources.items():
        patch = saved["groups"][group]["changes"]
        rows["spider"].update(patch["before"])
        rows["spider"].update(patch["after"])
        rows["trafilatura"].update(patch["trafilatura"])
    return sources


def identity(after):
    require(c.ex.SHA.fullmatch(after) and after != BEFORE, "wrong candidate digest")
    info = prev.identity(BEFORE)
    info.update(versions=VERSIONS, binary_sha256=dict(before=BEFORE, after=after))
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
                and subprocess.check_output([binary, "--version"], text=True, timeout=10).strip() == VERSIONS[name],
                f"wrong {name} binary")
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
            groups[group] = prev.observe(workers, requests, refs, prior, c.engine())
    require({k: digest(v.read_bytes()) for k, v in binaries.items()} == info["binary_sha256"]
            and os.sched_getaffinity(0) == {cpu} and archive() == sources, "build, CPU or inputs changed")
    return dict(identity=info, platform=platform.platform(), cpu=cpu, groups=groups)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--measure", type=Path)
    action.add_argument("--verify", type=Path)
    cli.add_argument("--after-sha256", required=True)
    for name in (*VERSIONS, "wcxb"):
        cli.add_argument("--" + name, type=Path)
    args = cli.parse_args()
    if any(bool(v) != bool(args.measure) for v in (args.before, args.after, args.wcxb)):
        cli.error("provide --before, --after and --wcxb only for --measure")
    if args.measure:
        if args.measure.exists():
            cli.error("use a new report path")
        binaries = {k: getattr(args, k).resolve(strict=True) for k in VERSIONS}
        sha = digest(binaries["after"].read_bytes())
    else:
        report = c.read(args.verify)
        saved = report.pop("summary")
        sha = report["identity"]["binary_sha256"]["after"]
    require(args.after_sha256 == sha, "wrong 0.70 digest")
    sources = archive()
    if args.measure:
        report = measure(binaries, args.wcxb, identity(sha), sources)
    summary = prev.summarize(report, identity(sha), sources)
    require(all(not g["changes"][k] for g in report["groups"].values()
                for k in ("before", "trafilatura")), "0.69 or peer output drift")
    if args.measure:
        c.save(args.measure, dict(report, summary=summary))
    else:
        require(c.ex.commitment(saved) == c.ex.commitment(summary), "summary drift")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
