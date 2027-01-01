"""Check whether a paired wall-time change is also visible in worker CPU time."""

import argparse
import json
import os
import platform
import signal
import sys
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay as ref
from peer import normalized
from replay import batch, digest, require

ROUNDS = 12


def schedule(ids):
    for i in range(ROUNDS):
        order = sorted(ids, key=lambda k: digest(f"article-repeat/{i}/{k}".encode()))
        yield order, list(ref.VERSIONS)[::1 if i % 2 == 0 else -1]


def ticks(pid):
    # Fields 14 and 15. Command names in field 2 may include spaces or ')'.
    fields = Path(f"/proc/{pid}/stat").read_bytes().rpartition(b") ")[2].split()
    return int(fields[11]) + int(fields[12])


def run(binary, frames, order):
    with batch.eff.worker([binary, "batch", "article"]) as proc:
        _, _, warm = batch.run_pass(proc, "article", order, frames)
        start = ticks(proc.pid)
        ns, kib, replies = batch.run_pass(proc, "article", order, frames)
        elapsed = ticks(proc.pid) - start
        require(warm == replies, "warm and timed results differ")
        proc.expected_exit = int(any(status != "ok" for _, status in replies.values()))
        return ns, elapsed, kib, replies


def measure(args, reference, cohorts):
    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one Linux CPU")
    paths = {key: getattr(args, key).resolve(strict=True) for key in ref.VERSIONS}

    def binaries():
        return {k: ref.score.articles.binary_info(p) for k, p in paths.items()}

    require(binaries() == reference["binaries"], "reader mismatch")
    groups = {}
    old = signal.signal(signal.SIGALRM, batch.eff.expired)
    try:
        for cohort, (fixtures, _, _) in cohorts.items():
            rows = reference["groups"][cohort]
            pages = list(ref.first.selected(args.wcxb, fixtures))
            frames = {k: json.dumps(raw.decode(), ensure_ascii=False).encode() + b"\n" for k, _, raw in pages}
            require(list(frames) == rows["ids"], "input mismatch")
            require(all(len(v) <= batch.eff.FRAME + 1 for v in frames.values()), "oversized frame")
            passes = []
            for order, pair in schedule(frames):
                samples = []
                for name in pair:
                    ns, cpu, kib, output = run(paths[name], frames, order)
                    for (k, _, _), expected in zip(pages, rows["rows"][name], strict=True):
                        body, status = normalized("spider", *output[k])
                        require(digest(body.encode()) == expected[-1] and status == expected[-2],
                                f"{name} output changed for {k}")
                    samples.append([name, ns, cpu, kib])
                passes.append(samples)
            groups[cohort] = passes
            print(cohort, "complete", file=sys.stderr, flush=True)
    finally:
        signal.signal(signal.SIGALRM, old)
    require(binaries() == reference["binaries"], "reader changed")
    return dict(reference=reference["summary"]["observations_sha256"], system=platform.platform(),
                cpu=next(iter(os.sched_getaffinity(0))), ticks_per_second=os.sysconf("SC_CLK_TCK"),
                groups=groups)


def metrics(ids, passes, hz):
    series = {k: [] for k in ref.VERSIONS}
    for (_, pair), samples in zip(schedule(ids), passes, strict=True):
        for name, (reader, ns, cpu, kib) in zip(pair, samples, strict=True):
            require(name == reader and all(type(v) is int and v > 0 for v in (ns, cpu, kib)),
                    "invalid observation")
            series[name].append((ns, cpu, kib))

    def paired(col):
        ratios = [b[col] / a[col] for a, b in zip(series["previous"], series["candidate"], strict=True)]
        return dict(candidate_over_previous=median(ratios), lower=sum(r < 1 for r in ratios),
                    equal=ratios.count(1), higher=sum(r > 1 for r in ratios))

    workers = {}
    for key, samples in series.items():
        ns, cpu, kib = zip(*samples)
        workers[key] = dict(pages_s=len(ids) * 1e9 / median(ns), worker_ms=median(cpu)*1000/hz,
                            retained_pss_kib=median(kib))
    return dict(pages=len(ids), rounds=ROUNDS, wall=paired(0), worker=paired(1), readers=workers)


def summarize(data, reference):
    require(data["reference"] == reference["summary"]["observations_sha256"], "wrong reference")
    hz = data["ticks_per_second"]
    require(data["system"].startswith("Linux-") and type(data["cpu"]) is int and data["cpu"] >= 0
            and type(hz) is int and hz > 0, "wrong host")
    require(set(data["groups"]) == set(ref.SPLITS), "wrong cohorts")
    groups = {name: metrics(reference["groups"][name]["ids"], data["groups"][name], hz) for name in ref.SPLITS}
    return dict(groups=groups, observations_sha256=ref.second.commitment(
        {k: v for k, v in data.items() if k != "summary"}))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--measure", type=Path)
    modes.add_argument("--verify", type=Path)
    cli.add_argument("--reference", type=Path, default=HERE / "results.json")
    for key in (*ref.VERSIONS, "wcxb"):
        cli.add_argument("--" + key, type=Path)
    ref.add_pair_argument(cli)
    args = cli.parse_args()
    cohorts = ref.cohorts()
    reference = json.loads(args.reference.read_bytes(), object_pairs_hook=batch.eff.ex.unique)
    require(reference["summary"] == ref.summarize(reference, cohorts, ref.PAIRS[args.pair]), "replay drift")
    if args.measure:
        if args.measure.exists() or not (args.previous and args.candidate and args.wcxb):
            cli.error("provide both readers, --wcxb and a new path")
        data = measure(args, reference, cohorts)
        data["summary"] = summarize(data, reference)
        with args.measure.open("x") as stream:
            print(json.dumps(data, separators=(",", ":")), file=stream)
    else:
        data = json.loads(args.verify.read_bytes(), object_pairs_hook=batch.eff.ex.unique)
        require(data["summary"] == summarize(data, reference), "summary drift")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
