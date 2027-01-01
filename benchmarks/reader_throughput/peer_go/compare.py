"""Compare two persistent offline JSONL workers on known WebMainBench pages."""

import argparse
import json
import os
import platform
import re
import signal
import subprocess
import sys
from contextlib import ExitStack, contextmanager
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import footprint
import go_comparison as go
import protocol as p
from run import counts, digest, engine, plain, require, tokens

WORKER = "af633c567fdcfe54e1bfcdfb90ea51a6cf116564fc8621619f8af4bed4cf883a"
FORMATS = {"spider": "markdown", "go": "text"}
NAMES = tuple(FORMATS)
TRIM = "glibc.malloc.mmap_threshold=524288:glibc.malloc.trim_threshold=524288"


def references(path):
    spider = p.read(path, False)
    p.check_reader(spider, True, True)
    require(spider["environment"].get("large_file"), "expected --large-file reference")
    raw = (HERE.parent / "go62.json").read_bytes()
    require(digest(raw) == go.REPORT, "Go reference changed")
    peer = json.loads(raw, object_pairs_hook=p.unique)
    require(p.canonical(go.report(peer["rows"])) == p.canonical(peer), "Go evidence changed")
    require(peer["inputs_sha256"] == spider["summary"]["inputs_sha256"], "different populations")
    return spider, peer


def decode(name, raw):
    require(raw.endswith(b"\n"), "missing or partial reply")
    row = json.loads(raw.decode(), object_pairs_hook=p.unique)
    field = FORMATS[name]
    require(set(row) == {"ok", field} and row["ok"] is True
            and type(row[field]) is str and row[field].strip(), f"unexpected {name} reply")
    return row[field]


@contextmanager
def worker(command, *, tunables=None):
    env = {"GOMAXPROCS": "1"}
    if tunables:
        env["GLIBC_TUNABLES"] = tunables
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env=env) as proc:
        try:
            yield proc
            proc.stdin.close()
            require(proc.wait(timeout=30) == 0 and not proc.stdout.read(1), "bad worker shutdown")
        finally:
            if proc.poll() is None:
                proc.kill()


def exchange(proc, frame):
    proc.stdin.write(frame)
    proc.stdin.flush()
    raw = proc.stdout.readline(64 * 1024**2)
    require(raw, "reader stopped")
    return raw


def trial(name, proc, frames, keys):
    inputs = [frames[k] for k in keys]
    start = perf_counter_ns()
    replies = [exchange(proc, frame) for frame in inputs]
    ns = perf_counter_ns() - start
    memory = footprint.rollup(proc.pid)
    outputs = {k: decode(name, raw) for k, raw in zip(keys, replies, strict=True)}
    sha = p.fingerprint([[k, digest(outputs[k])] for k in keys])
    return dict(reader=name, wall_ns=ns, output_sha256=sha, **memory), outputs


def validate(outputs, pages, spider, peer):
    md = engine()
    for key, value in outputs["go"].items():
        gold = tokens(plain(pages[key][1], md))
        require(counts(gold, value, "ok")[:4] == peer["rows"][key], "Go count drift on " + key)
        require(counts(gold, outputs["spider"][key], "ok", md) == spider["rows"][key]["spider"],
                "Spider count or digest drift on " + key)


def schedule(keys, smoke):
    yield NAMES, keys
    for i in range(1 if smoke else 4):
        yield (NAMES if i % 2 == 0 else NAMES[::-1]), p.page_order(keys, i + 1)


def selected(spider, smoke):
    cohort, _, _, _ = p.inputs()
    return p.sample(cohort, spider["frame_bytes"], smoke, not smoke)


def summarize(data, spider, peer, smoke, trim=False):
    fields = {"platform", "python", "cpus", "passes", "go_sha256"}
    if trim:
        fields.add("spider_glibc_tunables")
        require(data.get("spider_glibc_tunables") == TRIM, "wrong Spider profile")
    require(set(data) == fields, "unexpected fields")
    require(data["platform"].startswith("Linux") and re.fullmatch(r"3\.12\.\d+", data["python"]),
            "unexpected host or interpreter")
    cpus = data["cpus"]
    require(cpus and all(type(cpu) is int and cpu >= 0 for cpu in cpus)
            and cpus == sorted(set(cpus)), "invalid CPU list")
    keys = selected(spider, smoke)
    hashes = data["go_sha256"]
    require(len(hashes) == len(keys) and all(re.fullmatch("[a-f0-9]{64}", h) for h in hashes),
            "bad Go digests")
    expected = {"go": dict(zip(keys, hashes, strict=True)),
                "spider": {k: spider["rows"][k]["spider"][4] for k in keys}}
    timed = {name: [] for name in NAMES}
    for i, ((names, order), pair) in enumerate(zip(schedule(keys, smoke), data["passes"], strict=True)):
        for name, row in zip(names, pair, strict=True):
            require(set(row) == {"reader", "wall_ns", "output_sha256", "rss_kib", "pss_kib"}
                    and row["reader"] == name, "wrong reader or fields")
            sha = p.fingerprint([[k, expected[name][k]] for k in order])
            require(row["output_sha256"] == sha, "output or page order drift")
            for metric in ("wall_ns", "rss_kib", "pss_kib"):
                p.positive(row[metric])
            require(row["pss_kib"] <= row["rss_kib"], "invalid memory sample")
            if i:
                timed[name].append(row)
    summary = dict(smoke=smoke, pages=len(keys), pairs=len(timed["go"]), formats=FORMATS,
                   spider_version=spider["environment"]["spider"],
                   spider_binary_sha256=spider["environment"]["binary_sha256"],
                   go_module=peer["module"], go_binary_sha256=WORKER, go_version=peer["go"],
                   go_reference_sha256=go.REPORT, spider_reference_sha256=p.fingerprint(spider),
                   worker_source_sha256=digest((HERE / "worker.go").read_bytes()),
                   corpus_sha256=peer["corpus_sha256"], observations_sha256=p.fingerprint(data))
    for name, rows in timed.items():
        summary[name] = dict(median_pages_s=median(len(keys) * 1e9 / r["wall_ns"] for r in rows),
                             median_wall_ns=median(r["wall_ns"] for r in rows),
                             median_pss_kib=median(r["pss_kib"] for r in rows),
                             median_rss_kib=median(r["rss_kib"] for r in rows))
    ratios = [g["wall_ns"] / s["wall_ns"] for g, s in zip(timed["go"], timed["spider"], strict=True)]
    summary.update(paired_median_go_ns_over_spider_ns=median(ratios),
                   spider_faster_pairs=sum(r > 1 for r in ratios))
    if trim:
        summary["spider_glibc_tunables"] = TRIM
    return summary


def timeout(*_):
    raise TimeoutError("worker pass timed out")


def measure(args, spider, peer):
    require(sys.platform == "linux" and sys.version_info[:2] == (3, 12), "use Linux and Python 3.12")
    for package, pin in go.PACKAGES.items():
        require(version(package) == pin, f"expected {package}=={pin}")
    binary, worker_bin = args.spider.resolve(strict=True), args.go.resolve(strict=True)

    def check():
        require(digest(binary.read_bytes()) == spider["environment"]["binary_sha256"], "Spider changed")
        require(digest(worker_bin.read_bytes()) == WORKER, "Go worker changed")

    check()
    cohort, _, ids, pin = p.inputs()
    pages = p.prospective.load_pages(args.corpus.read_bytes(), cohort, ids, pin)
    keys = selected(spider, args.smoke)
    frames = {k: json.dumps(pages[k][0], ensure_ascii=False).encode() + b"\n" for k in keys}
    sizes = dict(zip(sorted(cohort), spider["frame_bytes"], strict=True))
    require(all(len(v) == sizes[k] + 1 for k, v in frames.items()), "frame drift")
    data = dict(platform=platform.platform(), python=platform.python_version(),
                cpus=sorted(os.sched_getaffinity(0)), passes=[])
    if args.trim:
        require(os.confstr("CS_GNU_LIBC_VERSION").startswith("glibc "), "use glibc")
        data["spider_glibc_tunables"] = TRIM
    signal.signal(signal.SIGALRM, timeout)
    with ExitStack() as stack:
        workers = {
            "spider": stack.enter_context(worker(
                [binary, "batch", "prose", "--markdown", "--large-file"],
                tunables=TRIM if args.trim else None)),
            "go": stack.enter_context(worker([worker_bin])),
        }
        warm = {}
        for i, (names, order) in enumerate(schedule(keys, args.smoke)):
            pair = []
            for name in names:
                signal.alarm(300)
                try:
                    row, outputs = trial(name, workers[name], frames, order)
                finally:
                    signal.alarm(0)
                if i:
                    require(outputs == warm[name], name + " output changed")
                else:
                    warm[name] = outputs
                pair.append(row)
            data["passes"].append(pair)
            print("Warm-up complete" if not i else f"Completed pair {i}", file=sys.stderr, flush=True)
    check()
    validate(warm, pages, spider, peer)
    data["go_sha256"] = [digest(warm["go"][k]) for k in keys]
    return data


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--measure", type=Path)
    action.add_argument("--verify", type=Path)
    cli.add_argument("--reference", type=Path, required=True)
    cli.add_argument("--smoke", action="store_true")
    cli.add_argument("--trim", action="store_true", help="set 512 KiB glibc thresholds for Spider only")
    for name in ("spider", "go", "corpus"):
        cli.add_argument("--" + name, type=Path)
    args = cli.parse_args()
    if any(bool(path) != bool(args.measure) for path in (args.spider, args.go, args.corpus)):
        cli.error("pass --spider, --go and --corpus only with --measure")
    spider, peer = references(args.reference)
    if args.measure:
        require(not args.measure.exists(), "use a new output path")
        data = measure(args, spider, peer)
        summary = summarize(data, spider, peer, args.smoke, args.trim)
        p.prospective.save(args.measure, dict(**data, summary=summary))
    else:
        data = json.loads(args.verify.read_bytes(), object_pairs_hook=p.unique)
        summary = data.pop("summary")
        require(p.canonical(summary) == p.canonical(summarize(data, spider, peer, args.smoke, args.trim)), "summary drift")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
