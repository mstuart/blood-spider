"""Compare retained Linux worker memory under four glibc allocator settings."""

import argparse
import json
import os
import platform
import signal
import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare import digest, p, references, require, selected, timeout, trial, worker

# Specify both thresholds. An explicit value disables glibc's dynamic adjustment.
PROFILES = {"default": ""}
for size in (131072, 524288, 1048576):
    PROFILES[str(size)] = f"glibc.malloc.mmap_threshold={size}:glibc.malloc.trim_threshold={size}"


def schedule(keys):
    names = list(PROFILES)
    for i in range(2 * len(names)):
        j = i % len(names)
        order = names[j:] + names[:j]
        yield p.page_order(keys, i + 1), order if i < len(names) else order[::-1]


def measure(args, ref):
    binary = args.spider.resolve(strict=True)
    require(sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1, "pin to one CPU on Linux")
    libc = os.confstr("CS_GNU_LIBC_VERSION")
    require(libc.startswith("glibc "), "use glibc")
    expected = ref["environment"]["binary_sha256"]
    require(digest(binary.read_bytes()) == expected, "wrong Spider")
    cohort, _, ids, pin = p.inputs()
    pages = p.prospective.load_pages(args.corpus.read_bytes(), cohort, ids, pin)
    keys = selected(ref, False)
    frames = {k: json.dumps(pages[k][0], ensure_ascii=False).encode() + b"\n" for k in keys}
    sizes = dict(zip(sorted(cohort), ref["frame_bytes"], strict=True))
    require(all(len(v) == sizes[k] + 1 for k, v in frames.items()), "frame drift")
    runs = []
    old = signal.signal(signal.SIGALRM, timeout)
    try:
        for order, names in schedule(keys):
            samples = []
            for name in names:
                signal.alarm(180)
                try:
                    with worker([binary, "batch", "prose", "--markdown", "--large-file"],
                                tunables=PROFILES[name]) as proc:
                        warm, _ = trial("spider", proc, frames, order)
                        row, _ = trial("spider", proc, frames, order)
                        require(warm["output_sha256"] == row["output_sha256"], "warmup mismatch")
                        require("libc.so.6" in Path(f"/proc/{proc.pid}/maps").read_text(),
                                "worker must use dynamic libc")
                        row["profile"] = name
                        samples.append(row)
                finally:
                    signal.alarm(0)
            runs.append(samples)
            print("Completed round", len(runs), file=sys.stderr, flush=True)
    finally:
        signal.signal(signal.SIGALRM, old)
    require(digest(binary.read_bytes()) == expected, "Spider changed")
    return dict(libc=libc, cpu=next(iter(os.sched_getaffinity(0))), platform=platform.platform(),
                profiles=PROFILES, reference=p.fingerprint(ref), rounds=runs)


def summarize(data, ref):
    require(data["reference"] == p.fingerprint(ref) and data["profiles"] == PROFILES, "input changed")
    require(data["libc"].startswith("glibc ") and data["platform"].startswith("Linux-")
            and type(data["cpu"]) is int and data["cpu"] >= 0, "unexpected host")
    keys = selected(ref, False)
    samples = {k: [] for k in PROFILES}
    for (order, names), run in zip(schedule(keys), data["rounds"], strict=True):
        sha = p.fingerprint([[k, ref["rows"][k]["spider"][4]] for k in order])
        for name, row in zip(names, run, strict=True):
            require(row["reader"] == "spider" and row["profile"] == name, "profile order changed")
            require(row["output_sha256"] == sha, "wrong page order or reply")
            for field in ("pss_kib", "rss_kib", "wall_ns"):
                p.positive(row[field])
            require(row["pss_kib"] <= row["rss_kib"], "bad memory reading")
            samples[name].append(row)
    results = {}
    for name, rows in samples.items():
        result = dict(pages_s=median(len(keys)*1e9 / r["wall_ns"] for r in rows),
                      pss_kib=median(r["pss_kib"] for r in rows),
                      rss_kib=median(r["rss_kib"] for r in rows))
        for field in ("wall_ns", "pss_kib"):
            ratios = [r[field] / b[field] for r, b in zip(rows, samples["default"], strict=True)]
            result[field + "_over_default"] = median(ratios)
            result[field + "_lower"] = sum(value < 1 for value in ratios)
        results[name] = result
    return dict(pages=len(keys), binary=ref["environment"]["binary_sha256"],
                rounds=len(data["rounds"]), results=results, observations_sha256=p.fingerprint(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--measure", type=Path)
    action.add_argument("--verify", type=Path)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--spider", type=Path)
    parser.add_argument("--corpus", type=Path)
    args = parser.parse_args()
    if any(bool(path) != bool(args.measure) for path in (args.spider, args.corpus)):
        parser.error("pass --spider and --corpus only with --measure")
    ref, _ = references(args.reference)
    if args.measure:
        require(not args.measure.exists(), "use a new output path")
        data = measure(args, ref)
        summary = summarize(data, ref)
        p.prospective.save(args.measure, dict(**data, summary=summary))
    else:
        data = json.loads(args.verify.read_bytes(), object_pairs_hook=p.unique)
        summary = data.pop("summary")
        require(p.canonical(summary) == p.canonical(summarize(data, ref)), "summary drift")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
