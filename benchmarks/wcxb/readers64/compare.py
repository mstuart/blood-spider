"""Compare saved article readers on the original WCXB membership. Linux only for measurement."""

import json
import sys


def peer():
    from trafilatura import extract

    stream = sys.stdin.buffer
    while raw := stream.readline(4 * 1024**2 + 2):
        if not raw.endswith(b"\n"):
            raise ValueError("truncated request")
        try:
            text = extract(json.loads(raw), output_format="txt", include_comments=False)
        except Exception:  # Count extractor failures on their original pages.
            reply = {"ok": False, "error": "exception"}
        else:
            reply = {"ok": bool(text), "text": text or ""}
            del text
        encoded = json.dumps(reply, ensure_ascii=False, separators=(",", ":")).encode()
        sys.stdout.buffer.write(encoded + b"\n")
        del raw, reply, encoded
        sys.stdout.buffer.flush()


if __name__ == "__main__" and sys.argv[1:] == ["--peer"]:
    peer()
    sys.exit()


import argparse
import platform
import re
import signal
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from wcxb import run as score
from membership import digest, require
from regions import efficiency as eff
from webmain.run import engine, plain

MODES = {"article": ["article"], "prose": ["prose"], "focus": ["markdown", "--focus"]}
READERS = (*MODES, "trafilatura")
PACKAGES = dict(line.split("==") for line in (HERE / "../../articles/requirements.txt").read_text().splitlines())
PACKAGES.update({"markdown-it-py": "4.0.0", "mdurl": "0.1.2"})


def schedule(ids):
    yield list(ids), READERS
    for i in range(len(READERS)):
        order = sorted(ids, key=lambda key: digest(f"wcxb64/{i}/{key}".encode()))
        yield order, READERS[i:] + READERS[:i]


def decode(name, raw):
    require(raw.endswith(b"\n") and len(raw) <= eff.REPLY, "bad frame")
    row = json.loads(raw, object_pairs_hook=eff.ex.unique)
    if "error" in row:
        require(set(row) == {"ok", "error"} and row["ok"] is False and row["error"], "bad error")
        return "", "error"
    field = {"article": "article", "focus": "markdown"}.get(name, "text")
    require(set(row) == {"ok", field}, "wrong format")
    text = row[field]["text"] if name == "article" else row[field]
    require(isinstance(text, str) and row["ok"] is bool(text), "wrong status")
    return text, "ok" if text else "abstain"


def run_pass(proc, name, order, frames):
    elapsed, outputs = 0, {}
    for key in order:
        signal.alarm(30)
        try:
            start = perf_counter_ns()
            proc.stdin.write(frames[key])
            proc.stdin.flush()
            raw = proc.stdout.readline(eff.REPLY + 1)
            elapsed += perf_counter_ns() - start
        finally:
            signal.alarm(0)
        outputs[key] = decode(name, raw)
    return elapsed, eff.pss(proc.pid), outputs


def article_text(binary, path, raw):
    path.write_bytes(raw)
    for attempt in range(6):
        try:
            return score.articles.extract(binary, path)
        except BlockingIOError:
            if attempt == 5:
                raise
            sleep(0.1 * 2**attempt)


def isolated_pss(commands, frames, rows):
    """Repeat the same schedule with only one reader resident at a time."""
    results = {}
    md = engine()
    old = signal.signal(signal.SIGALRM, eff.expired)
    try:
        for name, cmd in commands.items():
            samples = []
            with eff.worker(cmd) as proc:
                for i, (order, _) in enumerate(schedule(frames)):
                    _, kib, outputs = run_pass(proc, name, order, frames)
                    if not i:
                        warm = outputs
                        proc.expected_exit = int(name in MODES and any(s != "ok" for _, s in outputs.values()))
                    require(outputs == warm, "isolated worker output drift")
                    samples.append(kib)
            for key, row in zip(frames, rows[name], strict=True):
                text, status = warm[key]
                if name == "focus" and text:
                    text = plain(text, md)
                if name == "article" and text:
                    text += "\n"
                expected = "error" if name == "article" and row[-2] == "exit 2" else row[-2]
                require(status == expected and digest(text.encode()) == row[-1], "isolated result mismatch")
            results[name] = samples
    finally:
        signal.signal(signal.SIGALRM, old)
    return results


def measure(repo, binary):
    require(platform.python_version() == "3.12.14" and sys.platform == "linux", "expected Linux Python 3.12.14")
    require(all(version(k) == v for k, v in PACKAGES.items()), "dependency drift")
    info = score.articles.binary_info(binary)
    require(eff.SPIDER.fullmatch(info["version"]), "wrong build")
    pages = score.inputs(repo)
    frames = {k: json.dumps(raw.decode(), ensure_ascii=False).encode() + b"\n" for k, _, _, raw in pages}
    require(all(len(v) <= eff.FRAME + 1 for v in frames.values()), "oversize request")
    commands = {name: [binary, "batch", *mode] for name, mode in MODES.items()}
    commands["trafilatura"] = [sys.executable, "-B", __file__, "--peer"]
    warm, passes = {}, []
    with ExitStack() as stack:
        old = signal.signal(signal.SIGALRM, eff.expired)
        stack.callback(signal.signal, signal.SIGALRM, old)
        workers = {name: stack.enter_context(eff.worker(cmd)) for name, cmd in commands.items()}
        for i, (order, names) in enumerate(schedule(frames)):
            results = []
            for name in names:
                proc = workers[name]
                ns, kib, outputs = run_pass(proc, name, order, frames)
                if i == 0:
                    warm[name] = outputs
                    proc.expected_exit = int(name in MODES and any(s != "ok" for _, s in outputs.values()))
                require(outputs == warm[name], f"unstable {name} results")
                results.append([name, ns if i else None, kib])
            passes.append(results)
            print("Completed pass", i, flush=True)

    rows = {name: [] for name in READERS}
    md = engine()
    with TemporaryDirectory() as tmp:
        for key, _, item, raw in pages:
            for name in READERS:
                text, status = warm[name][key]
                if name == "article":
                    direct, result = article_text(binary, Path(tmp) / "page.html", raw)
                    require(direct.rstrip("\n") == text.rstrip("\n") and
                            (result if result in ("ok", "abstain") else "error") == status,
                            "article batch and single-page results differ")
                    text, status = direct, result
                if name == "focus" and text:
                    text = plain(text, md)
                rows[name].append(score.count(item, text, status))
    isolated = isolated_pss(commands, frames, rows)
    require(score.articles.binary_info(binary) == info, "binary changed")
    return dict(wcxb=score.REV, manifest=score.PIN, ids=list(frames), columns=score.COLUMNS,
                spider=info, platform=platform.platform(), python=platform.python_version(),
                packages=PACKAGES, passes=passes, rows=rows, isolated_pss_kib=isolated)


def summarize(data):
    pages = score.manifest()
    require(data["ids"] == list(pages) and data["wcxb"] == score.REV and data["manifest"] == score.PIN,
            "wrong membership")
    require(data["columns"] == score.COLUMNS and set(data["rows"]) == set(READERS), "wrong schema")
    require(data["python"] == "3.12.14" and data["packages"] == PACKAGES and
            data["platform"].startswith("Linux-") and eff.SPIDER.fullmatch(data["spider"]["version"])
            and eff.ex.SHA.fullmatch(data["spider"]["sha256"]), "wrong environment")
    require(set(data["isolated_pss_kib"]) == set(READERS), "wrong isolated workers")
    labels = score.archived()["snippet_totals"]
    times, memory, readers = ({r: [] for r in READERS}, {r: [] for r in READERS}, {})
    for i, ((_, names), results) in enumerate(zip(schedule(pages), data["passes"], strict=True)):
        for reader, (name, ns, kib) in zip(names, results, strict=True):
            require(reader == name and type(kib) is int and kib > 0, "invalid pass")
            if not i:
                require(ns is None, "timed warmup")
                continue
            require(type(ns) is int and ns > 0, "invalid duration")
            times[name].append(ns)
            memory[name].append(kib)
    for name, rows in data["rows"].items():
        for page, row, totals in zip(pages.values(), rows, labels, strict=True):
            require(all(type(v) is int and v >= 0 for v in row[:-2]), "invalid counts")
            hit, extra, missed, four, more, lost, exact, pos, neg, status, sha = row
            require(hit + missed == page[-1] and four + lost == max(1, page[-1] - 3), "wrong reference")
            require(exact in (0, 1) and (not exact or more + lost == 0), "invalid exact match")
            require(pos <= totals[0] and neg <= totals[1] and eff.ex.SHA.fullmatch(sha), "bad snippets or hash")
            if status != "ok":
                require(status in ("empty", "abstain", "error", "exit 2", "timeout")
                        and hit + extra + four + more + pos + neg == 0 and sha == digest(b""), "invalid failure")
            else:
                require(sha != digest(b""), "empty success")
        readers[name] = dict(rows=rows, scores=score.summary(rows, labels))
    result = {}
    for name, reader in readers.items():
        isolated = data["isolated_pss_kib"][name]
        require(len(isolated) == len(READERS) + 1 and all(type(n) is int and n > 0 for n in isolated),
                "invalid isolated PSS")
        item = dict(reader["scores"], pages_s=len(pages)*1e9/median(times[name]),
                    retained_pss_kib=median(memory[name]), isolated_pss_kib=median(isolated[1:]))
        if name in MODES:
            group = dict(candidate=reader, previous=readers["article"], trafilatura=readers["trafilatura"])
            item["word_f1_minus_trafilatura"] = score.bootstrap(group)["word_f1_differences"]["trafilatura"]
            item["median_paired_speedup"] = median(
                b / a for a, b in zip(times[name], times["trafilatura"], strict=True)
            )
        result[name] = item
    return dict(pages=len(pages), domains=len({v[0] for v in pages.values()}), readers=result,
                observations_sha256=eff.ex.commitment({k: v for k, v in data.items() if k != "summary"}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--measure", type=Path)
    modes.add_argument("--verify", type=Path)
    parser.add_argument("--wcxb", type=Path)
    parser.add_argument("--spider", type=Path)
    args = parser.parse_args()
    if args.measure:
        if not args.wcxb or not args.spider or args.measure.exists():
            parser.error("provide --wcxb, --spider and a new report path")
        data = measure(args.wcxb, args.spider.resolve(strict=True))
        data["summary"] = summarize(data)
        with args.measure.open("x") as stream:
            json.dump(data, stream, separators=(",", ":"))
            stream.write("\n")
    else:
        data = json.loads(args.verify.read_bytes(), object_pairs_hook=eff.ex.unique)
        require(data["summary"] == summarize(data), "summary drift")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
