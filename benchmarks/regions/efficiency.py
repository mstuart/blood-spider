"""Compare two warm Linux JSONL workers on a fixed sample of known mixed pages.

--measure NEW --full JSONL[.gz] --spider BIN [--focus] [--reference main61.json]
--verify NEW [--focus] [--reference main61.json] needs only the standard library.

Both readers receive one pre-encoded page at a time. Sum wall time from write
through reply for each pass, excluding controller-side checks. Sample retained
PSS after the last reply of each pass, not peak or whole-system memory.
"""

import json
import sys

FRAME = 4 * 1024**2
REPLY = 6 * FRAME + 1024


# Load no corpus, scores or controller in the Trafilatura worker. Match
# Spider's wire format and release the page and Markdown before waiting.
def serve():
    from trafilatura import extract

    stream = sys.stdin.buffer
    while raw := stream.readline(FRAME + 2):
        if len(raw) > FRAME + 1 or not raw.endswith(b"\n"):
            raise ValueError("invalid frame")
        value = extract(json.loads(raw), output_format="markdown", include_comments=False) or ""
        reply = json.dumps({"ok": bool(value), "markdown": value}, ensure_ascii=False, separators=(",", ":"))
        del value, raw
        sys.stdout.buffer.write(reply.encode() + b"\n")
        del reply
        sys.stdout.buffer.flush()


if __name__ == "__main__" and sys.argv[1:] == ["--peer"]:
    serve()
    sys.exit()


import argparse
import platform
import signal
import subprocess
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compare_development as comparison
from development import baseline, digest, ex, require, SPIDER

READERS = ("spider", "trafilatura")
SIZE = 128
ROUNDS = 4


def sample(cohort):
    require(len(cohort) >= SIZE, "short cohort")
    return sorted(cohort, key=lambda k: digest("regions/efficiency/1/" + k))[:SIZE]


def schedule(keys):
    yield keys, READERS  # one full untimed pass
    for i in range(ROUNDS):
        yield sorted(keys, key=lambda k: digest(f"{i}/{k}")), READERS if i % 2 == 0 else READERS[::-1]


def frames(full, cohort, keys):
    import screen

    # screen.pages verifies the complete source before reading records.
    wanted = set(keys)
    result = {}
    for key, page in screen.pages(full):
        if key not in wanted:
            continue
        source = screen.scrub(screen.parse(page["html"]))
        require(digest(source) == cohort[key][2], "scrubbed input drift")
        raw = json.dumps(source, ensure_ascii=False).encode()
        require(0 < len(raw) <= FRAME, "encoded page exceeds batch limit")
        result[key] = raw + b"\n"
    require(set(result) == wanted, "missing page")
    return result


def stamp(raw):
    require(len(raw) <= REPLY and raw.endswith(b"\n"), "oversized or truncated reply")
    row = json.loads(raw, object_pairs_hook=ex.unique)
    require(set(row) == {"ok", "markdown"} and type(row["markdown"]) is str
            and row["ok"] is bool(row["markdown"]), "invalid Markdown reply")
    text = row["markdown"]
    return ["ok", digest(text)] if text.strip() else ["empty", digest("")]


def pss(pid):
    for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
        if line.startswith("Pss:"):
            _, size, unit = line.split()
            require(unit == "kB", "unexpected PSS unit")
            return int(size)
    raise ValueError("PSS unavailable")


def expired(*_):
    raise TimeoutError("worker did not reply")


@contextmanager
def worker(command):
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as proc:
        try:
            yield proc
            proc.stdin.close()
            require(proc.wait(timeout=ex.TIMEOUT) == proc.expected_exit and not proc.stdout.read(1),
                    "worker shutdown failed")
        finally:
            if proc.poll() is None:
                proc.kill()


def run_pass(proc, keys, requests):
    elapsed = 0
    outputs = {}
    for key in keys:
        frame = requests[key]
        signal.alarm(ex.TIMEOUT)
        try:
            start = perf_counter_ns()
            proc.stdin.write(frame)
            proc.stdin.flush()
            raw = proc.stdout.readline(REPLY + 1)
            elapsed += perf_counter_ns() - start
        finally:
            signal.alarm(0)
        outputs[key] = stamp(raw)
    return elapsed, pss(proc.pid), outputs


def commitment(keys, results):
    return ex.commitment([[k, *results[k]] for k in keys])


def measure(binary, full, cohort, keys, plan, focus, expected):
    require(sys.platform == "linux" and platform.python_version() == plan["python"], "wrong platform or Python")
    for package, pin in plan["packages"].items():
        require(version(package) == pin, f"expected {package}=={pin}")
    sha = digest(binary.read_bytes())
    name = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
    requests = frames(full, cohort, keys)
    mode = "--focus" if focus else "--main"
    observations, warm = [], {}
    previous = signal.signal(signal.SIGALRM, expired)
    try:
        with (worker([binary, "batch", "markdown", mode, "--large-file"]) as spider,
              worker([sys.executable, "-B", __file__, "--peer"]) as peer):
            readers = dict(spider=spider, trafilatura=peer)
            for i, (order, pair) in enumerate(schedule(keys)):
                row = []
                for reader in pair:
                    proc = readers[reader]
                    elapsed, retained, outputs = run_pass(proc, order, requests)
                    if not i:
                        warm[reader] = outputs
                        proc.expected_exit = int(reader == "spider" and any(s == "empty" for s, _ in outputs.values()))
                        if reader == "trafilatura":
                            require(outputs == expected[reader], "Trafilatura reference drift")
                    require(outputs == warm[reader], f"{reader} output changed between passes")
                    row.append([reader, elapsed if i else None, retained, commitment(order, outputs)])
                observations.append(row)
                print(f"Completed {'round ' + str(i) if i else 'warmup'}", file=sys.stderr, flush=True)
    finally:
        signal.signal(signal.SIGALRM, previous)
    require(digest(binary.read_bytes()) == sha, "binary changed")
    changes = {k: v for k, v in warm["spider"].items() if v != expected["spider"][k]}
    return dict(platform=platform.platform(), version=name, binary_sha256=sha, mode=mode,
                spider_changes=changes, passes=observations)


def summarize(report, keys, cohort, expected, reference, plan, focus):
    require(report["platform"].startswith("Linux-") and SPIDER.fullmatch(report["version"])
            and ex.SHA.fullmatch(report["binary_sha256"]), "bad environment")
    require(report["mode"] == ("--focus" if focus else "--main"), "wrong mode")
    changes = report["spider_changes"]
    for key, stamp_row in changes.items():
        require(key in expected["spider"] and stamp_row != expected["spider"][key], "invalid patch")
        status, sha = stamp_row
        require(ex.SHA.fullmatch(sha) and status == ("empty" if sha == digest("") else "ok"), "bad stamp")
    actual = {**expected, "spider": expected["spider"] | changes}
    times = {r: [] for r in READERS}
    retained = {r: [] for r in READERS}
    for i, ((order, pair), rows) in enumerate(zip(schedule(keys), report["passes"], strict=True)):
        for name, (reader, ns, kib, sha) in zip(pair, rows, strict=True):
            require(reader == name and sha == commitment(order, actual[name]), "wrong reader or output digest")
            require(type(kib) is int and kib > 0, "invalid retained PSS")
            if i == 0:
                require(ns is None, "timed warmup")
                continue
            require(type(ns) is int and ns > 0, "invalid elapsed time")
            times[name].append(ns)
            retained[name].append(kib)
    ratios = [b / a for a, b in zip(times["spider"], times["trafilatura"], strict=True)]
    readers = {r: dict(median_wall_ns=median(times[r]), pages_s=len(keys)*1e9/median(times[r]),
                       median_retained_pss_kib=median(retained[r]),
                       empty=sum(s == "empty" for s, _ in actual[r].values())) for r in READERS}
    return dict(pages=len(keys), sites=len({cohort[k][0] for k in keys}), rounds=ROUNDS,
                inputs_sha256=ex.commitment([[k, cohort[k][2]] for k in keys]),
                python=plan["python"], packages=plan["packages"], reference=reference,
                first_sha256=comparison.dev.FIRST, spider_reference_differences=len(changes),
                readers=readers, median_paired_trafilatura_ns_over_spider_ns=median(ratios),
                spider_faster_rounds=sum(r > 1 for r in ratios),
                observations_sha256=ex.commitment({k: v for k, v in report.items() if k != "summary"}))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--measure", type=Path)
    mode.add_argument("--verify", type=Path)
    cli.add_argument("--reference", type=Path, default=HERE / "main61.json")
    cli.add_argument("--focus", action="store_true")
    cli.add_argument("--spider", type=Path)
    cli.add_argument("--full", type=Path)
    args = cli.parse_args()
    if bool(args.measure) != bool(args.spider) or bool(args.measure) != bool(args.full):
        cli.error("--spider and --full are required only for --measure")
    if args.measure and args.measure.exists():
        cli.error("use a new report path")
    data, prior = baseline()
    cohort = data["retained"]
    reference, current = comparison.load(args.reference, prior, cohort)
    keys, plan = sample(cohort), ex.protocol(data)
    expected = dict(spider={k: current[k][3:] for k in keys},
                    trafilatura={k: prior[k]["trafilatura"][3:] for k in keys})
    if args.measure:
        report = measure(args.spider.resolve(strict=True), args.full, cohort, keys, plan, args.focus, expected)
    else:
        report = json.loads(args.verify.read_bytes(), object_pairs_hook=ex.unique)
    summary = summarize(report, keys, cohort, expected, reference, plan, args.focus)
    if args.measure:
        ex.base.save(args.measure, dict(report, summary=summary))
    else:
        require(ex.commitment(report["summary"]) == ex.commitment(summary), "summary drift")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
