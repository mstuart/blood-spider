"""Time two persistent prose --markdown --large-file workers on all 388 known pages.

Use --mixed to identify both builds and their expected replies. Verification is
offline and checks consistency of the recorded observations, not the host clock.
"""

import argparse
import json
import platform
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from statistics import median
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mixed
import protocol as p
from run import digest, require

NAMES = ("baseline", "spider")
PAIRS = {"48-49": mixed.PAIRS["48-49"], "49-50": {"baseline": "spider 0.49.0", "spider": "spider 0.50.0"}}
COUNTERS = ("nr_throttled", "throttled_usec")


def cpu_stat():
    # Cgroup-wide v2 counters, including activity unrelated to the workers.
    try:
        fields = dict(line.split() for line in Path("/sys/fs/cgroup/cpu.stat").read_text().splitlines())
        return {k: int(fields[k]) for k in COUNTERS}
    except (OSError, KeyError):
        return {}


def schedule(rows):
    for i in range(10):
        yield NAMES if i % 2 == 0 else NAMES[::-1], p.page_order(rows, i + 1)


def run(name, worker, keys, pages, rows):
    sources = [pages[k][0] for k in keys]
    before = cpu_stat()
    start = perf_counter_ns()
    replies = [worker.prose_many([source]) for source in sources]
    elapsed = perf_counter_ns() - start
    after = cpu_stat()
    stamps = []
    for key, (reply,) in zip(keys, replies, strict=True):
        text, status = mixed.measure.interpret("spider", reply)
        stamp = [status, digest(text)]
        require(stamp == rows[key][name][3:], f"{name} output drift on {key}")
        stamps.append([key, *stamp])
    return [name, elapsed, p.fingerprint(stamps), {k: after[k] - before[k] for k in before}]


def summarize(data, reference):
    rows = reference["rows"]
    times = {name: [] for name in NAMES}
    for (order, keys), pair in zip(schedule(rows), data["rounds"], strict=True):
        for expected, (name, ns, sha, counters) in zip(order, pair, strict=True):
            require(name == expected, "wrong reader order")
            p.positive(ns)
            require(sha == p.commitment(keys, rows, name), "wrong page order or output drift")
            require(counters.keys() in (set(), set(COUNTERS))
                    and all(type(n) is int and n >= 0 for n in counters.values()), "invalid CPU counters")
            times[name].append(ns)
    ratios = [a / b for a, b in zip(times["baseline"], times["spider"], strict=True)]
    return dict(pages=len(rows), versions=reference["environment"]["versions"],
                mixed_sha256=p.fingerprint(reference),
                observations_sha256=p.fingerprint([data["platform"], data["rounds"]]),
                median_wall_ns={k: median(v) for k, v in times.items()},
                median_pages_s={k: median(len(rows) * 1e9 / n for n in v) for k, v in times.items()},
                paired_median_baseline_ns_over_spider_ns=median(ratios),
                spider_faster_rounds=sum(r > 1 for r in ratios))


def verify(data, reference):
    require(set(data) == {"platform", "rounds", "summary"} and isinstance(data["platform"], str)
            and data["platform"], "wrong fields")
    require(p.canonical(data["summary"]) == p.canonical(summarize(data, reference)), "wrong summary")


def measure(binaries, corpus, reference):
    env, rows = reference["environment"], reference["rows"]
    require(platform.python_version() == env["python"], "Python version changed")

    def check_files():
        require(digest(mixed.CLIENT.read_bytes()) == env["client_sha256"], "client changed")
        for name in NAMES:
            require(digest(binaries[name].read_bytes()) == env["binary_sha256"][name], name + " changed")

    check_files()
    for name in NAMES:
        version = subprocess.check_output([binaries[name], "--version"], text=True, timeout=10)
        require(version.strip() == env["versions"][name], "wrong " + name + " version")
    cohort, _, ids, pin = p.inputs()
    pages = p.prospective.load_pages(corpus.read_bytes(), cohort, ids, pin)

    import blood_spider

    require(Path(blood_spider.__file__).resolve() == mixed.CLIENT, "wrong client")
    rounds = []
    with ExitStack() as stack:
        workers = {}
        for name in NAMES:
            client = blood_spider.Spider(binaries[name])
            workers[name] = stack.enter_context(client.prose_session(markdown=True, large_file=True))
            run(name, workers[name], p.page_order(rows, 0), pages, rows)  # discard warm-up
        for order, keys in schedule(rows):
            rounds.append([run(n, workers[n], keys, pages, rows) for n in order])
            print(f"Completed pair {len(rounds)}", file=sys.stderr, flush=True)
    check_files()
    data = dict(platform=platform.platform(), rounds=rounds)
    data["summary"] = summarize(data, reference)
    return data


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    for flag in ("measure", "verify"):
        mode.add_argument("--" + flag, type=Path)
    cli.add_argument("--mixed", type=Path, required=True)
    cli.add_argument("--pair", choices=PAIRS, required=True)
    for name in (*NAMES, "corpus"):
        cli.add_argument("--" + name, type=Path)
    args = cli.parse_args()
    inputs = (args.baseline, args.spider, args.corpus)
    if (args.verify and any(inputs)) or (args.measure and not all(inputs)):
        cli.error("supply --baseline, --spider and --corpus only for measurement")
    if args.measure and args.measure.exists():
        cli.error("use a new report path")
    reference = json.loads(args.mixed.read_bytes(), object_pairs_hook=p.unique)
    mixed.verify(reference, PAIRS[args.pair])
    if args.measure:
        binaries = {n: getattr(args, n).resolve(strict=True) for n in NAMES}
        data = measure(binaries, args.corpus, reference)
        p.prospective.save(args.measure, data)
    else:
        data = json.loads(args.verify.read_bytes(), object_pairs_hook=p.unique)
        verify(data, reference)
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
