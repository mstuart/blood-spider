"""Compare two fresh Spider workers on known WebMainBench pages, eight pairs.

Each worker warms on all 388 frames, runs one timed full pass, then reads the
largest frame followed by the sixteen smallest. Wall time includes the Python
client. CPU ticks and memory cover the worker. Optional throttling counters
cover its cgroup. VmHWM spans startup through the last probe, before shutdown.
Offline verification checks recorded consistency.
"""

import argparse
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
import footprint
import paired
import protocol as p
from run import digest, require

BASE = "ba304765401698fce3ccaa1a2cb57c57a5bf8b7ca6b61f0dc1fa5742cd6bc35e"
NAMES = ("before", "after")
STAGES = ("full", "largest", "small")


def schedule(ref):
    rows = ref["rows"]
    ranked = sorted(zip(ref["frame_bytes"], sorted(rows), strict=True))
    largest = [ranked[-1][1]]
    small = [key for size, key in ranked[:16]]
    require(ranked[-1][0] >= 524288 > ranked[15][0], "wrong probe sizes")
    for i in range(8):
        yield NAMES if i % 2 == 0 else NAMES[::-1], dict(
            warmup=p.page_order(rows, 0), full=p.page_order(rows, i + 1), largest=largest, small=small)


def high_water(pid):
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmHWM:"):
            _, amount, unit = line.split()
            require(unit == "kB", "unknown VmHWM unit")
            return int(amount)
    raise ValueError("missing VmHWM")


def trial(name, binary, orders, pages, rows, cpu):
    import blood_spider

    result = dict(name=name, outputs={})
    with blood_spider.Spider(binary).prose_session(markdown=True, large_file=True) as worker:
        pid = worker._pipes.proc.pid
        require(os.sched_getaffinity(pid) == {cpu}, "worker affinity changed")
        for stage, keys in orders.items():
            # Both builds must reproduce the same per-page statuses and Markdown digests.
            _, ns, stamp, counters = paired.run("spider", worker, keys, pages, rows, cpu=stage == "full")
            result["outputs"][stage] = stamp
            if stage == "full":
                result.update(wall_ns=ns, counters=counters)
            if stage != "warmup":
                result[stage] = footprint.rollup(pid)
        result["vmhwm_kib"] = high_water(pid)
    return result


def check_environment(env, ref):
    origin = ref["environment"]
    require(origin["binary_sha256"] == BASE and origin["spider"] == "spider 0.69.0"
            and origin.get("large_file") and origin.get("prose") and origin.get("all_known")
            and len(ref["rows"]) == 388, "need the all69 prose --large-file reference")
    require(set(env) == {"python", "platform", "cpu", "libc", "binary_sha256", "versions", "client_sha256"}
            and env["platform"].startswith("Linux-") and env["python"] == origin["python"]
            and type(env["cpu"]) is int and env["cpu"] >= 0
            and re.fullmatch(r"glibc [0-9]+\.[0-9]+", env["libc"]), "wrong runtime")
    hashes, versions = env["binary_sha256"], env["versions"]
    require(set(hashes) == set(versions) == set(NAMES) and hashes["before"] == BASE
            and hashes["after"] != BASE and re.fullmatch("[0-9a-f]{64}", hashes["after"])
            and versions["before"] == origin["spider"] and versions["after"] in (origin["spider"], "spider 0.70.0")
            and env["client_sha256"] == origin["client_sha256"], "wrong build or client")


def summarize(data, ref):
    check_environment(data["environment"], ref)
    values = {name: [] for name in NAMES}
    hz = None
    for (order, orders), pair in zip(schedule(ref), data["pairs"], strict=True):
        expected = {stage: p.commitment(keys, ref["rows"], "spider") for stage, keys in orders.items()}
        for name, run in zip(order, pair, strict=True):
            require(set(run) == {"name", "outputs", "wall_ns", "counters", "vmhwm_kib", *STAGES}
                    and run["name"] == name and run["outputs"] == expected, "wrong order or outputs")
            counters = run["counters"]
            fields = {"worker_ticks", "clock_hz"}
            require(set(counters) in (fields, fields.union(paired.COUNTERS))
                    and all(type(n) is int and n >= 0 for n in counters.values()), "wrong CPU counters")
            hz = hz or counters["clock_hz"]
            require(hz == counters["clock_hz"] > 0 and counters["worker_ticks"] > 0, "wrong worker ticks")
            metrics = dict(wall_ns=run["wall_ns"], vmhwm_kib=run["vmhwm_kib"])
            for stage in STAGES:
                sample = run[stage]
                require(set(sample) == set(footprint.METRICS)
                        and sample["pss_kib"] <= sample["rss_kib"], "wrong memory sample")
                metrics.update({f"{stage}_{key}": n for key, n in sample.items()})
            require(all(type(n) is int and n > 0 for n in metrics.values()), "invalid time or memory")
            metrics["worker_ms"] = counters["worker_ticks"] * 1000 / hz
            values[name].append(metrics)
    summary = dict(pages=len(ref["rows"]), fresh_pairs=len(data["pairs"]), reference_sha256=p.fingerprint(ref),
                   observations_sha256=p.fingerprint([data["environment"], data["pairs"]]), metrics={})
    for key in values["before"][0]:
        before, after = ([m[key] for m in values[n]] for n in NAMES)
        ratios = [a / b for a, b in zip(before, after, strict=True)]
        summary["metrics"][key] = dict(before_median=median(before), after_median=median(after),
                                       paired_median_before_over_after=median(ratios),
                                       after_lower=sum(r > 1 for r in ratios), tied=ratios.count(1))
    return summary


def verify(data, ref):
    require(set(data) == {"environment", "pairs", "summary"}, "wrong report fields")
    require(p.canonical(data["summary"]) == p.canonical(summarize(data, ref)), "wrong summary")


def measure(binaries, corpus, ref):
    import blood_spider

    require(Path(blood_spider.__file__).resolve() == footprint.CLIENT.resolve(), "wrong Python client")
    require(not any(k.startswith(("MALLOC_", "GLIBC_TUNABLES", "LD_PRELOAD", "LD_AUDIT"))
                    and v for k, v in os.environ.items()), "use default glibc allocator settings")
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})

    def identity():
        return dict(binary_sha256={k: digest(path.read_bytes()) for k, path in binaries.items()},
                    client_sha256=digest(footprint.CLIENT.read_bytes()))

    hashes = identity()
    versions = {k: subprocess.check_output([path, "--version"], text=True, timeout=10).strip()
                for k, path in binaries.items()}
    env = dict(python=platform.python_version(), platform=platform.platform(), cpu=cpu,
               libc=os.confstr("CS_GNU_LIBC_VERSION"), versions=versions, **hashes)
    check_environment(env, ref)
    cohort, _, ids, pin = p.inputs()
    pages = p.prospective.load_pages(corpus.read_bytes(), cohort, ids, pin)
    sizes = [len(json.dumps(pages[k][0], ensure_ascii=False).encode()) for k in sorted(cohort)]
    require(sizes == ref["frame_bytes"], "wrong frame sizes")
    pairs = []
    for order, orders in schedule(ref):
        pairs.append([trial(n, binaries[n], orders, pages, ref["rows"], cpu) for n in order])
        print(f"Completed fresh pair {len(pairs)}", file=sys.stderr, flush=True)
    require(identity() == hashes, "client or binary changed")
    data = dict(environment=env, pairs=pairs)
    data["summary"] = summarize(data, ref)
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    for mode in ("measure", "verify"):
        action.add_argument("--" + mode, type=Path)
    cli.add_argument("--reference", type=Path, required=True)
    for field in (*NAMES, "corpus"):
        cli.add_argument("--" + field, type=Path)
    args = cli.parse_args()
    inputs = (args.before, args.after, args.corpus)
    if (args.measure and not all(inputs)) or (args.verify and any(inputs)):
        cli.error("supply --before, --after and --corpus only for measurement")
    if args.measure and (sys.platform != "linux" or args.measure.exists()):
        cli.error("measurement requires Linux and a new report path")
    ref = p.read(args.reference, False)
    if args.measure:
        result = measure({n: getattr(args, n).resolve(strict=True) for n in NAMES}, args.corpus, ref)
    else:
        result = json.loads(args.verify.read_bytes(), object_pairs_hook=p.unique)
    verify(result, ref)
    if args.measure:
        p.prospective.save(args.measure, result)
    print(json.dumps(result["summary"], indent=2))
