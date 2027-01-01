"""Sample retained Linux RSS and PSS after replies, never peak memory.

Run offline with --report prose.json --spider BIN --corpus JSONL --measure NEW,
then check with --report prose.json --verify NEW. Add --smoke to both commands
for one four-page pair. Verification checks consistency, not host observations.
"""

import sys
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
BINDING = HERE.parents[1] / "bindings/python"
CLIENT = BINDING / "blood_spider/__init__.py"


# Dispatch before importing any controller, scoring or verification machinery.
# The local page and reply both go out of scope before the acknowledgement.
def reply(stream, size, reader):
    raw = stream.read(size)
    if len(raw) != size:
        raise EOFError("short HTML frame")
    html = raw.decode()
    del raw
    status, value = reader(html)
    if status is None:
        status = "ok" if value.strip() else "empty"
    return status, sha256(value.encode()).hexdigest()


def serve(reader, worker=0):
    print(worker, flush=True)
    stream = sys.stdin.buffer
    while header := stream.read(4):
        if len(header) != 4:
            raise EOFError("short frame length")
        print(*reply(stream, int.from_bytes(header, "big"), reader), flush=True)


def child(name, binary):
    if "trafilatura" in sys.modules or "blood_spider" in sys.modules:
        raise RuntimeError("reader preloaded")
    if name == "spider":
        sys.path.insert(0, str(BINDING))
        import blood_spider

        if Path(blood_spider.__file__).resolve() != CLIENT:
            raise RuntimeError("wrong client")
        with blood_spider.Spider(binary).prose_session(markdown=True, large_file=True) as session:
            def spider(html):
                page, = session.prose_many([html])
                if page.error is not None:
                    return "error", ""
                return None, page.value

            serve(spider, session._pipes.proc.pid)
    elif name == "trafilatura":
        from trafilatura import extract

        def trafilatura(html):
            value = extract(html, output_format="markdown", include_comments=False)
            return ("none", "") if value is None else (None, value)

        serve(trafilatura)
    else:
        raise ValueError("unknown reader")


if __name__ == "__main__" and sys.argv[1:2] == ["--child"]:
    child(*sys.argv[2:])
    sys.exit()


import argparse
import json
import platform
import re
import subprocess
from importlib.metadata import version
from statistics import median

sys.path.insert(0, str(HERE))
import protocol as p
from run import digest, require

STAGES = ("first_reply", "after_warmup", "after_second_pass")
METRICS = ("rss_kib", "pss_kib")


def reference(path, smoke):
    report = json.loads(path.read_bytes(), object_pairs_hook=p.unique)
    small = report["summary"]["smoke"]
    require(type(small) is bool and (smoke or not small), "smoke report needs --smoke")
    p.verify(report, small)
    env = report["environment"]
    require(env.get("prose") and env.get("large_file"), "need a prose --large-file report")
    return report


def passes(report, smoke):
    cohort, _, _, _ = p.inputs()
    keys = p.sample(cohort, report["frame_bytes"], smoke,
                    not smoke and report["environment"].get("all_known", False))
    return dict(zip(STAGES, (keys[:1], keys, p.page_order(keys, 1)), strict=True))


def reader_orders(smoke):
    return (p.READERS,) if smoke else (p.READERS, p.READERS[::-1]) * 2


def rollup(pid):
    fields = {}
    for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
        key, _, value = line.partition(":")
        if key in ("Rss", "Pss"):
            amount, unit = value.split()
            require(unit == "kB", "unknown smaps unit")
            fields[key.lower() + "_kib"] = int(amount)
    return fields


def trial(name, binary, orders, frames, rows):
    flags = ["-IB"] if sys.flags.isolated else ["-B"]
    command = [sys.executable, *flags, __file__, "--child", name, binary]
    samples = {"reader": name}
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        worker = int(proc.stdout.readline())
        if name == "spider":
            parent = next(s for s in Path(f"/proc/{worker}/status").read_text().splitlines()
                          if s.startswith("PPid:"))
            require(int(parent.split()[1]) == proc.pid, "wrong worker parent")
        else:
            require(worker == 0, "unexpected worker")
        for stage, keys in orders.items():
            stamps = []
            for key in keys:
                proc.stdin.write(frames[key])
                proc.stdin.flush()
                stamp = proc.stdout.readline().decode("ascii").split()
                require(stamp == rows[key][name][3:], f"{name} output drift on {key}")
                stamps.append([key, *stamp])
            snapshot = dict(outputs_sha256=p.fingerprint(stamps), python=rollup(proc.pid))
            if worker:
                snapshot["worker"] = rollup(worker)
            samples[stage] = snapshot
        proc.stdin.close()
        try:
            require(proc.wait(timeout=40) == 0 and not proc.stdout.read(), "reader shutdown failed")
        except subprocess.TimeoutExpired:
            proc.kill()
            raise
    return samples


def measure(report, smoke, binary, corpus):
    require(sys.platform == "linux" and sys.version_info[:2] == (3, 12), "use Linux and Python 3.12")
    for package, pin in report["summary"]["packages"].items():
        require(version(package) == pin, f"expected {package}=={pin}")
    env = report["environment"]

    def check_files():
        require(digest(binary.read_bytes()) == env["binary_sha256"], "wrong executable")
        require(digest(CLIENT.read_bytes()) == env["client_sha256"], "wrong Python client")

    check_files()
    cohort, _, ids, pin = p.inputs()
    pages = p.prospective.load_pages(corpus.read_bytes(), cohort, ids, pin)
    orders = passes(report, smoke)
    frames = {}
    for key in orders["after_warmup"]:
        body = pages[key][0].encode()
        frames[key] = len(body).to_bytes(4, "big") + body
    del pages
    require(subprocess.check_output([binary, "--version"], text=True, timeout=10).strip() == env["spider"],
            "wrong Spider version")
    pairs = []
    for i, order in enumerate(reader_orders(smoke), 1):
        pairs.append([trial(name, binary, orders, frames, report["rows"]) for name in order])
        print(f"Completed fresh pair {i}", file=sys.stderr, flush=True)
    check_files()
    data = dict(python=platform.python_version(), platform=platform.platform(), pairs=pairs)
    data["summary"] = summarize(data, report, smoke)
    return data


def summarize(data, report, smoke):
    require(re.fullmatch(r"3\.12\.\d+", data["python"]) and data["platform"].startswith("Linux-"),
            "wrong runtime")
    orders = passes(report, smoke)
    pairs = data["pairs"]
    totals = {name: {stage: {m: [] for m in METRICS} for stage in STAGES} for name in p.READERS}
    for order, pair in zip(reader_orders(smoke), pairs, strict=True):
        for name, trial_data in zip(order, pair, strict=True):
            require(set(trial_data) == {"reader", *STAGES} and trial_data["reader"] == name, "wrong trial")
            parts = ("python", "worker") if name == "spider" else ("python",)
            for stage, keys in orders.items():
                sample = trial_data[stage]
                require(set(sample) == {"outputs_sha256", *parts}, "wrong process coverage")
                require(sample["outputs_sha256"] == p.commitment(keys, report["rows"], name), "output drift")
                for part in parts:
                    fields = sample[part]
                    require(set(fields) == set(METRICS) and all(type(n) is int for n in fields.values())
                            and 0 < fields["pss_kib"] <= fields["rss_kib"], "invalid smaps values")
                for metric in METRICS:
                    totals[name][stage][metric].append(sum(sample[part][metric] for part in parts))
    medians = {name: {stage: {m: median(values) for m, values in fields.items()}
                      for stage, fields in stages.items()} for name, stages in totals.items()}
    return dict(smoke=smoke, pages=len(orders["after_warmup"]), fresh_pairs=len(pairs),
                report_sha256=p.fingerprint(report),
                observations_sha256=p.fingerprint([data["python"], data["platform"], pairs]),
                median_retained=medians)


def verify(data, report, smoke):
    require(set(data) == {"python", "platform", "pairs", "summary"}, "wrong fields")
    require(p.canonical(data["summary"]) == p.canonical(summarize(data, report, smoke)), "wrong summary")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--report", type=Path, required=True)
    cli.add_argument("--smoke", action="store_true")
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--measure", type=Path)
    action.add_argument("--verify", type=Path)
    cli.add_argument("--spider", type=Path)
    cli.add_argument("--corpus", type=Path)
    args = cli.parse_args()
    if bool(args.spider) != bool(args.measure) or bool(args.corpus) != bool(args.measure):
        cli.error("supply --spider and --corpus only for measurement")
    if args.measure and args.measure.exists():
        cli.error("use a new output path")
    source = reference(args.report, args.smoke)
    result = (measure(source, args.smoke, args.spider.resolve(strict=True), args.corpus) if args.measure
              else json.loads(args.verify.read_bytes(), object_pairs_hook=p.unique))
    verify(result, source, args.smoke)
    if args.measure:
        p.prospective.save(args.measure, result)
    print(json.dumps(result["summary"], indent=2))
