"""Compare 0.60, the first 0.61 repair, and the optimized path on identical inputs."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import timing

VERSIONS = {"previous": "spider 0.60.0", "original": "spider 0.61.0", "optimized": "spider 0.61.0"}
ORDERS = list(timing.permutations(VERSIONS)) * 2


def stats(runs):
    result = {}
    for key in ("previous", "original"):
        ratios = [row[key]["elapsed_ns"] / row["optimized"]["elapsed_ns"] for row in runs]
        result[key] = dict(wins=sum(x > 1 for x in ratios), ratio=statistics.median(ratios))
    return result


def check(data):
    require = timing.require
    require(data["versions"] == VERSIONS, "wrong executable versions")
    require(len(data["cpu"]) == 1, "pin to a single CPU")
    builds = data["binaries"]
    require(set(builds) == VERSIONS.keys() and len(set(builds.values())) == 3, "need three distinct builds")
    require(all(len(bytes.fromhex(d)) == 32 for d in builds.values()), "invalid binary digest")
    require(set(data["cases"]) == timing.BREAKS.keys(), "wrong inputs")
    for name, sep in timing.BREAKS.items():
        case = data["cases"][name]
        frames, _ = timing.work(sep, 8192)
        require(case["input"] == timing.sha256(frames).hexdigest(), "input changed")
        runs = case["runs"]
        require([tuple(r) for r in runs] == ORDERS, "wrong trial order")
        for trial in runs:
            for obs in trial.values():
                for key in ("elapsed_ns", "sampled_hwm_kib", "samples"):
                    require(type(obs[key]) is int and obs[key] > 0, "invalid observation")
                require(obs["samples"] >= 3, "insufficient memory samples")
        require(stats(runs) == case["stats"], "incorrect paired summary")


def measure(builds):
    cpu = sorted(os.sched_getaffinity(0))
    timing.require(len(cpu) == 1, "pin to a single CPU with taskset")
    versions = {k: subprocess.check_output([v, "--version"], text=True, timeout=10).strip()
                for k, v in builds.items()}
    timing.require(versions == VERSIONS, "wrong executable versions")
    hashes = {k: timing.sha256(v.read_bytes()).hexdigest() for k, v in builds.items()}
    cases = {}
    for name, sep in timing.BREAKS.items():
        frames, expected = timing.work(sep, 8192)

        def trial(key):
            command = [builds[key], "batch", "xpath", timing.SELECTOR, "--repair-html"]
            return timing.trial(command, frames, expected)

        for key in builds:
            trial(key)
        runs = [{key: trial(key) for key in order} for order in ORDERS]
        cases[name] = dict(input=timing.sha256(frames).hexdigest(), runs=runs, stats=stats(runs))
    return dict(versions=versions, binaries=hashes, cpu=cpu, cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in VERSIONS:
        parser.add_argument("--" + key, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path)
    mode.add_argument("--output", type=Path)
    args = parser.parse_args()
    paths = {k: getattr(args, k) for k in VERSIONS}
    if args.verify:
        if any(paths.values()):
            parser.error("--verify takes one saved report")
        data = json.loads(args.verify.read_bytes())
    else:
        if not all(paths.values()):
            parser.error("supply --previous, --original and --optimized")
        data = measure({k: p.resolve(strict=True) for k, p in paths.items()})
    check(data)
    if args.output:
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(data, output, indent=2)
            output.write("\n")
    print(json.dumps({k: v["stats"] for k, v in data["cases"].items()}, indent=2))


if __name__ == "__main__":
    main()
