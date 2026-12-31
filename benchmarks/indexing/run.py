"""Paired wall time through identical clients using two native releases."""

import argparse
from contextlib import ExitStack
from dataclasses import asdict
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
common = runpy.run_path(str(HERE.parent / "sessions/run.py"))
suite = common["suite"]
check = suite["check"]
digest = suite["output_hash"]
read = common["read"]
signature = common["signature"]
VERSIONS = ("0.21.0", "0.22.0")
MODES = ("schema", "strict", "recover", "sparse")
BLOCKS = 3
ROUNDS = 12


def sparse():
    def row(i, value):
        return f'<section data-key="r{i}"><b>{value}</b></section>'

    schema = dict(rows="section", key="id", fields=[
        dict(name="fare", css="b", type="integer"),
        dict(name="id", css=":scope", attr="data-key"),
    ])
    sample = "".join(row(i, 29) for i in range(750))
    pages, expected = [], []
    for page in range(32):
        keys = (749 - page, page + 351, page * 2)
        pages.append("".join(row(i, 50 + page) for i in keys))
        expected.append([dict(key=f"r{i}", ok=True,
                              data=dict(id=f"r{i}", fare=50 + page),
                              status=dict(id="ok", fare="ok")) for i in keys])
    return schema, sample, pages, expected


def expected():
    saved = read(suite["ARCHIVE"])
    suite["verify"](saved)
    return {**saved["outputs"], "sparse": sparse()[-1]}


def sequence(mode):
    return list(permutations((*VERSIONS, "lxml") if mode == "recover" else VERSIONS))


def summarize(rows, answers):
    check(len(rows) == BLOCKS * ROUNDS, "wrong round count")
    results = {}
    for mode in MODES:
        orders = sequence(mode)
        seen = {m: [] for m in orders[0]}
        for i, trial in enumerate(rows):
            check(set(trial) == set(MODES), "missing or extra mode")
            order = orders[i % len(orders)]
            for key, (name, ns, answer) in zip(order, trial[mode], strict=True):
                check(name == key and type(ns) is int and ns > 0, "unbalanced measurements")
                check(answer == digest(answers["lxml" if name == "lxml" else mode]), "answers changed")
                seen[key].append(ns)
        prev, curr = VERSIONS
        pairs = list(zip(seen[curr], seen[prev], strict=True))
        results[mode] = dict(median_ns={m: median(s) for m, s in seen.items()},
                             wins=sum(a < b for a, b in pairs),
                             ratio=round(median(a / b for a, b in pairs), 6))
        if "lxml" in seen:
            results[mode]["wins_vs_lxml"] = sum(a < b for a, b in zip(seen[curr], seen["lxml"], strict=True))
    return results


def verify(data):
    check(data["fixtures"] == suite["fixture_digest"](), "fixture drift")
    check(data["sparse"] == digest(sparse()), "sparse fixture drift")
    check(data["lxml"] == "6.1.1", "use lxml 6.1.1")
    check(set(data["binaries"]) == set(VERSIONS), "wrong versions")
    for h in [*data["binaries"].values(), data["client"]]:
        check(len(h) == 64 and all(c in "0123456789abcdef" for c in h), "invalid digest")
    summary = summarize(data["rows"], expected())
    check(data["summary"] == summary, "wrong summary")
    return summary


def prepare(path, native):
    suite["prepare"](native, path)
    schema, sample, pages, _ = sparse()
    (path / "sparse.json").write_text(json.dumps(schema), encoding="utf8")
    (path / "sparse.html").write_text(sample, encoding="utf8")
    subprocess.run([native, "record", "sparse.html", "--schema", "sparse.json",
                    "--output", "rows.json"], cwd=path, check=True, timeout=30)
    batches = {}
    for mode in MODES:
        if mode == "sparse":
            batches[mode] = [(pages, dict(baseline=path / "rows.json"))]
            continue
        batches[mode] = []
        for k, group in suite["PAGES"].items():
            inputs = [html for _, html, _ in group]
            options = (dict(schema=path / k / "schema.json") if mode == "schema"
                       else dict(baseline=path / k / "baseline.json"))
            if mode == "recover":
                options["recover_at"] = 75
            batches[mode].append((inputs, options))
    return batches


def run(files, probe):
    sys.path.insert(0, str(HERE.parents[1] / "bindings/python"))
    import blood_spider

    binaries = dict(zip(VERSIONS, files, strict=True))
    for v, exe in binaries.items():
        actual = subprocess.check_output([exe, "--version"], text=True, timeout=10).strip()
        check(actual == "spider " + v or (probe and v == VERSIONS[1]), "wrong binary version")
    code = Path(blood_spider.__file__)
    hashes = [signature(f) for f in [*files, code]]
    clients = {k: blood_spider.Spider(exe) for k, exe in binaries.items()}
    answers = expected()
    peer, lxml, libxml = suite["lxml_reader"]()
    rows = []
    start = common["quota"]()
    with TemporaryDirectory() as tmp:
        batches = prepare(Path(tmp), files[0])
        for _ in range(BLOCKS):
            with ExitStack() as stack:
                sessions = {(name, mode): [
                    (inputs, stack.enter_context(c.extract_session(**args))) for inputs, args in batch
                ] for name, c in clients.items() for mode, batch in batches.items()}
                for i in range(-1, ROUNDS):
                    trial = {}
                    for j in range(len(MODES)):
                        mode = MODES[(j + i) % len(MODES)]
                        orders = sequence(mode)
                        trial[mode] = []
                        for name in orders[i % len(orders)]:
                            t = perf_counter_ns()
                            if name == "lxml":
                                raw = peer()
                            else:
                                raw = [p for inputs, s in sessions[name, mode] for p in s.extract_many(inputs)]
                            ns = perf_counter_ns() - t
                            if name == "lxml":
                                values = raw
                            elif mode == "sparse":
                                values = [[asdict(r) for r in p.unwrap()] for p in raw]
                                check(all(p.ok for p in raw), "unexpected sparse page error")
                            else:
                                values = common["normalize"](raw)
                            check(values == answers["lxml" if name == "lxml" else mode], f"{mode} changed")
                            trial[mode].append([name, ns, digest(values)])
                            del raw, values
                    if i >= 0:
                        rows.append(trial)
    end = common["quota"]()
    check(hashes == [signature(f) for f in [*files, code]], "client or binary changed")
    if probe:
        return dict(probe_only=True, summary=summarize(rows, answers))
    data = dict(binaries=dict(zip(VERSIONS, hashes[:-1], strict=True)), client=hashes[-1],
                python=platform.python_version(), lxml=lxml, libxml=libxml, rows=rows,
                fixtures=suite["fixture_digest"](), sparse=digest(sparse()),
                quota_hits=end-start if end is not None and start is not None else None,
                summary=summarize(rows, answers))
    verify(data)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--verify", nargs="?", type=Path, const=HERE / "results.json")
    action.add_argument("--compare", type=Path, nargs=2, metavar=("PREVIOUS", "CURRENT"))
    action.add_argument("--probe", type=Path, nargs=2, metavar=("PREVIOUS", "CANDIDATE"))
    args = parser.parse_args()
    if args.verify:
        print(verify(read(args.verify)))
    else:
        paths = [p.resolve(strict=True) for p in args.compare or args.probe]
        print(json.dumps(run(paths, bool(args.probe)), indent=2))
