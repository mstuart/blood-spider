"""Run or replay the paired offline Python Markdown benchmark."""

import argparse
import json
import platform
import subprocess
import sys
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
BINDING = HERE.parents[1] / "bindings" / "python"
sys.path[:0] = [str(HERE), str(BINDING)]
import protocol as p
from run import counts, digest, engine, plain, require, tokens


def interpret(name, reply):
    if name == "spider":
        if reply.error is not None:
            require(not reply.ok and reply.value is None and reply.error, "bad Spider error")
            return "", "error"
        require(reply.ok == bool(reply.value), "bad Spider status")
        reply = reply.value
    elif reply is None:
        return "", "none"
    require(type(reply) is str, "expected Markdown output")
    return reply, "ok" if reply.strip() else "empty"


def start(binary, stack, source, large_file=False, prose=False):
    require("blood_spider" not in sys.modules and "trafilatura" not in sys.modules, "reader preloaded")
    before = perf_counter_ns()
    import blood_spider

    client = blood_spider.Spider(binary)
    if prose:
        session = stack.enter_context(client.prose_session(markdown=True, large_file=large_file))
        read_batch = session.prose_many
    else:
        worker = (client.markdown_session(main=True, large_file=True) if large_file
                  else client.markdown_session(main=True))
        read_batch = stack.enter_context(worker).markdown_many

    def spider(html):
        result, = read_batch([html])
        return result

    first = spider(source)
    elapsed = perf_counter_ns() - before
    require(Path(blood_spider.__file__).resolve() == BINDING / "blood_spider/__init__.py", "wrong client")
    before = perf_counter_ns()
    from trafilatura import extract

    def trafilatura(html):
        return extract(html, output_format="markdown", include_comments=False)

    second = trafilatura(source)
    other = perf_counter_ns() - before
    readers = {"spider": spider, "trafilatura": trafilatura}
    return readers, {"spider": (elapsed, first), "trafilatura": (other, second)}


def score(keys, pages, previous, outputs):
    md = engine()
    rows = {}
    for key in keys:
        gold = tokens(plain(pages[key][1], md))
        require(len(gold) == previous[key]["words"], "reference drift")
        rows[key] = {name: counts(gold, *outputs[name][key], md) for name in p.READERS}
    return rows


def timed(name, reader, order, pages, expected):
    sources = [pages[k][0] for k in order]
    before = perf_counter_ns()
    replies = [reader(source) for source in sources]
    elapsed = perf_counter_ns() - before
    stamps = []
    for key, reply in zip(order, replies, strict=True):
        value, status = interpret(name, reply)
        require((value, status) == expected[key], f"{name} output drift on {key}")
        stamps.append([key, status, digest(value)])
    return [name, elapsed, p.fingerprint(stamps)]


def measure(binary, corpus, smoke, replay=None, large_file=False, prose=False, all_known=False):
    require(sys.version_info[:2] == (3, 12), "use Python 3.12")
    for package, pin in p.prospective.protocol()["packages"].items():
        require(version(package) == pin, f"expected {package}=={pin}")
    cohort, previous, ids, pin = p.inputs()
    pages = p.prospective.load_pages(corpus.read_bytes(), cohort, ids, pin)
    sizes = [len(json.dumps(pages[k][0], ensure_ascii=False).encode()) for k in sorted(cohort)]
    keys = p.sample(cohort, sizes, smoke, all_known)
    pages = {key: pages[key] for key in keys}

    def hashes():
        return dict(binary_sha256=digest(binary.read_bytes()),
                    client_sha256=digest((BINDING / "blood_spider/__init__.py").read_bytes()))

    identity = hashes()
    ver = subprocess.check_output([binary, "--version"], timeout=10, text=True).strip()
    env = dict(python=platform.python_version(), platform=platform.platform(), spider=ver, **identity)
    if replay:
        require(large_file == replay["environment"].get("large_file", False),
                "use the recorded --large-file setting")
        p.check_reader(replay, prose, all_known)
    if all_known:
        env["all_known"] = True
    if prose:
        env["prose"] = True
    if large_file:
        env["large_file"] = True
    startup, rounds, outputs = {}, [], {}
    with ExitStack() as stack:
        readers, first = start(binary, stack, pages[keys[0]][0], large_file, prose)
        for name in p.READERS:
            elapsed, reply = first[name]
            text, status = interpret(name, reply)
            startup[name] = [elapsed, p.fingerprint([[keys[0], status, digest(text)]])]
            outputs[name] = {key: interpret(name, readers[name](pages[key][0])) for key in keys}
            require(outputs[name][keys[0]] == (text, status), "startup output drift")
        if not replay:
            for i in range(2 if smoke else 6):
                order = p.page_order(keys, i + 1)
                names = p.READERS if i % 2 == 0 else p.READERS[::-1]
                rounds.append([timed(n, readers[n], order, pages, outputs[n]) for n in names])
                print(f"Completed paired round {i + 1}", file=sys.stderr, flush=True)
    require(hashes() == identity, "reader changed during measurement")
    rows = score(keys, pages, previous, outputs)
    if replay:
        require(rows == replay["rows"], "output or score changed")
        return replay
    report = dict(environment=env, frame_bytes=sizes, startup=startup, rounds=rounds, rows=rows)
    report["summary"] = p.summarize(report, smoke)
    p.verify(report, smoke)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--spider", type=Path, required=True)
    cli.add_argument("--corpus", type=Path, required=True)
    cli.add_argument("--smoke", action="store_true")
    cli.add_argument("--large-file", action="store_true",
                     help="opt into 4 MiB decoded HTML with Spider 0.39 or later")
    cli.add_argument("--prose", action="store_true",
                     help="read article bodies with prose --markdown")
    cli.add_argument("--all-known", action="store_true",
                     help="run all 388 known development pages instead of the 97-page size sample")
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--measure", type=Path)
    action.add_argument("--replay", type=Path)
    args = cli.parse_args()
    if args.measure and args.measure.exists():
        cli.error("use a new report path")
    saved = p.read(args.replay, args.smoke) if args.replay else None
    result = measure(args.spider.resolve(strict=True), args.corpus, args.smoke, saved, args.large_file, args.prose, args.all_known)
    if args.measure:
        p.prospective.save(args.measure, result)
        print(json.dumps(result["summary"], indent=2))
    else:
        print("Matched all page statuses, counts and Markdown digests for both readers")
