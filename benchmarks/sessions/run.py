"""Time the typed Python client on two fixed baselines, then check every reply."""

import argparse
from contextlib import ExitStack
from dataclasses import asdict
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import platform
import runpy
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
suite = runpy.run_path(str(HERE.parent / "checked" / "run.py"))
check = suite["check"]
METHODS = ("fresh", "reuse", "lxml")
ORDERS = tuple(permutations(METHODS))
BLOCKS = 3
ROUNDS = 12


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=suite["unique"])


def signature(path):
    return sha256(path.read_bytes()).hexdigest()


def expected():
    report = read(suite["ARCHIVE"])
    suite["verify"](report)
    return {k: report["outputs"]["lxml" if k == "lxml" else "recover"] for k in METHODS}


def summarize(rows, answers):
    check(len(rows) == BLOCKS * ROUNDS, "wrong round count")
    samples = {method: [] for method in METHODS}
    for index, row in enumerate(rows):
        check(len(row) == len(METHODS), "incomplete comparison")
        order = ORDERS[index % len(ORDERS)]
        for target, (name, ns, digest) in zip(order, row, strict=True):
            check(name == target and type(ns) is int and ns > 0, "invalid observation")
            check(digest == suite["output_hash"](answers[name]), "values or statuses changed")
            samples[name].append(ns)
    wins = {}
    ratios = {}
    for other in ("fresh", "lxml"):
        pairs = list(zip(samples["reuse"], samples[other], strict=True))
        wins[other] = sum(a < b for a, b in pairs)
        ratios[other] = round(median(a / b for a, b in pairs), 6)
    return dict(median_ns={k: median(v) for k, v in samples.items()},
                reuse_wins=wins, median_paired_ratio=ratios)


def verify(data):
    check(data["fixtures"] == suite["fixture_digest"](), "fixture mismatch")
    check(data["blocks"] == BLOCKS and data["rounds_per_block"] == ROUNDS, "design changed")
    check(data["lxml"] == "6.1.1", "wrong lxml version")
    check(data["spider"] == "spider 0.21.0", "wrong release")
    for key in ("binary", "client"):
        value = data[key]
        check(len(value) == 64 and all(c in "0123456789abcdef" for c in value), f"invalid {key} digest")
    result = summarize(data["rows"], expected())
    check(data["summary"] == result, "summary changed")
    return result


def quota():
    path = Path("/sys/fs/cgroup/cpu.stat")
    if not path.is_file():
        return None
    return int(dict(line.split() for line in path.read_text().splitlines())["nr_throttled"])


def normalize(pages):
    frames = []
    for page in pages:
        check(page.value is not None and page.error is None, "missing rows")
        frames.append({"ok": page.ok, "rows": [asdict(r) for r in page.value]})
    return suite["normalize"]("batch.recover", frames)


def run(binary):
    sys.path.insert(0, str(ROOT / "bindings" / "python"))
    import blood_spider

    client = blood_spider.Spider(binary)
    code = Path(blood_spider.__file__)
    hashes = signature(binary), signature(code)
    peer, version, libxml = suite["lxml_reader"]()
    check(version == "6.1.1", "install lxml==6.1.1")
    answers = expected()
    rows = []
    start = quota()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        suite["prepare"](binary, root)
        inputs = {k: [page for _, page, _ in group] for k, group in suite["PAGES"].items()}
        rules = {k: dict(baseline=root / k / "baseline.json", recover_at=75) for k in inputs}

        def fresh():
            return [page for k, html in inputs.items() for page in client.extract_many(html, **rules[k])]

        def reuse():
            return [page for k, html in inputs.items() for page in sessions[k].extract_many(html)]

        methods = dict(fresh=fresh, reuse=reuse, lxml=peer)
        for _ in range(BLOCKS):
            with ExitStack() as stack:
                sessions = {k: stack.enter_context(client.extract_session(**rule)) for k, rule in rules.items()}
                for i in range(-1, ROUNDS):
                    row = []
                    for method in ORDERS[max(i, 0) % len(ORDERS)]:
                        before = perf_counter_ns()
                        raw = methods[method]()
                        ns = perf_counter_ns() - before
                        out = raw if method == "lxml" else normalize(raw)
                        check(out == answers[method], f"changed output in {method}")
                        row.append([method, ns, suite["output_hash"](out)])
                        del raw
                    if i >= 0:
                        rows.append(row)
    end = quota()
    check((signature(binary), signature(code)) == hashes, "binary or client changed")
    report = dict(binary=hashes[0], client=hashes[1], blocks=BLOCKS, rounds_per_block=ROUNDS,
                  spider=subprocess.check_output([binary, "--version"], text=True, timeout=10).strip(),
                  python=platform.python_version(), lxml=version, libxml=libxml, rows=rows,
                  quota_hits=end-start if end is not None and start is not None else None,
                  fixtures=suite["fixture_digest"](), summary=summarize(rows, answers))
    verify(report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--spider", type=Path)
    action.add_argument("--verify", nargs="?", type=Path, const=HERE / "results.json")
    args = parser.parse_args()
    if args.verify:
        print(verify(read(args.verify)))
    else:
        print(json.dumps(run(args.spider.resolve(strict=True)), indent=2))
