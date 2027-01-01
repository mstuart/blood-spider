"""Warm-reader development comparison on repository examples. Linux, Python 3.12."""

import json
import sys


def peer(kind):
    from trafilatura import extract

    fmt, field = ("txt", "text") if kind == "article" else ("markdown", "markdown")
    for raw in sys.stdin.buffer:
        page = json.loads(raw)
        try:
            text = extract(page, output_format=fmt, include_comments=False) or ""
        except Exception:
            reply = {"ok": False, "error": "extraction failed"}
        else:
            reply = {"ok": bool(text), field: text}
            del text
        print(json.dumps(reply, ensure_ascii=False, separators=(",", ":")), flush=True)
        del reply, raw, page


if __name__ == "__main__" and sys.argv[1:2] == ["--peer"]:
    peer(sys.argv[2])
    sys.exit()


import os
import platform
import signal
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from wcxb.readers64 import compare as batch
from webmain.run import counts, digest, engine, f1, require, tokens

# A reference is the readable text of these nodes in source order. For a story
# exclude metadata and replies. For mixed pages keep headings and table labels.
CASES = {
    "article": {
        "article": "article p",
        "harbor-notice": "[itemprop=articleBody] p",
        "shore-survey": "article > p, article > ul",
        "friday-ferry": "#article-body p",
        "marsh-update": "section p:not([hidden])",
        "marsh-siblings": "section p:not([hidden])",
    },
    "mixed": {
        "catalog-controls": "main h1, main ul",
        "connection-table": "main table",
        "harbor-glossary": "main",
        "harbor-guide": "main > h1, main > p, main > h2, main > table",
        "pier-walk": "main",
        "prose-table": "article",
    },
}
OLD = '<div class="loading"><div></div></div>'
SPLIT = '<div class="headline"></div>\n<div class="body"><div></div></div>'
ROUNDS, COPIES = 6, 16


def fixtures(kind):
    from bs4 import BeautifulSoup

    gold, frames, inputs = {}, {}, {}
    for name, selector in CASES[kind].items():
        source = "marsh-update" if name == "marsh-siblings" else name
        html = (HERE.parents[1] / "examples" / (source + ".html")).read_text(encoding="utf-8")
        if source != name:
            require(html.count(OLD) == 1, "unexpected loading markup")
            html = html.replace(OLD, SPLIT)
        soup = BeautifulSoup(html, "html.parser")
        for node in soup.select("s, del"):
            node.decompose()
        reference = " ".join(node.get_text(" ", strip=True) for node in soup.select(selector))
        gold[name] = tokens(reference)
        require(len(gold[name]) >= 4, "short reference")
        inputs[name] = [digest(html), digest(reference)]
        frame = json.dumps(html, ensure_ascii=False).encode() + b"\n"
        for i in range(COPIES):
            frames[(name, i)] = frame
    if kind == "article":
        require(gold["marsh-update"] == gold["marsh-siblings"], "different story")
    return gold, frames, digest(json.dumps(inputs, sort_keys=True))


def measure(binary, kind):
    gold, frames, fingerprint = fixtures(kind)
    md = engine() if kind == "mixed" else None
    commands = {"focus": [binary, "batch", "markdown", "--focus"]} if md else {
        "article": [binary, "batch", "article"],
        "retry": [binary, "batch", "article", "--resolve-streams"],
    }
    commands["trafilatura"] = [sys.executable, "-IB", __file__, "--peer", kind]
    names = list(commands)
    samples = {name: [] for name in names}
    warm = {name: {} for name in names}
    with ExitStack() as stack:
        old = signal.signal(signal.SIGALRM, batch.eff.expired)
        stack.callback(signal.signal, signal.SIGALRM, old)
        workers = {name: stack.enter_context(batch.eff.worker(cmd)) for name, cmd in commands.items()}
        for i in range(ROUNDS + 1):
            order = sorted(frames, key=lambda k: digest(f"{i}/{k}"))
            offset = i % len(names)
            for name in names[offset:] + names[:offset]:
                mode = "focus" if md else ("article" if name == "retry" else name)
                ns, kib, outputs = batch.run_pass(workers[name], mode, order, frames)
                for (page, _), answer in outputs.items():
                    require(warm[name].setdefault(page, answer) == answer, "output drift")
                if i:
                    samples[name].append([ns, kib])
                else:
                    failed = any(status != "ok" for _, status in outputs.values())
                    workers[name].expected_exit = int(name != "trafilatura" and failed)

    for name, results in warm.items():
        require(results.keys() == gold.keys(), "missing response")
        rows = {}
        for key, (text, status) in results.items():
            row = counts(gold[key], text, status, md if text else None)
            rows[key] = [len(gold[key]), *row[:4]]
        ns, kib = zip(*samples[name])
        values = [mean(f1(row[1:], row[0], n) for row in rows.values()) for n in (1, 4)]
        record = dict(group=kind, reader=name, inputs=fingerprint, rows=rows, passes=samples[name],
                      word=values[0], four=values[1], pages_s=len(frames)*1e9/median(ns),
                      pss_kib=median(kib), empty=sum(v[1] == 0 and v[-1] != "error" for v in rows.values()),
                      errors=sum(v[-1] == "error" for v in rows.values()))
        print("READER_SAMPLE", json.dumps(record, sort_keys=True))


def main(binary):
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    packages = {p: version(p) for p in ("trafilatura", "lxml", "markdown-it-py", "beautifulsoup4")}
    require(packages["trafilatura"] == "2.4.0", "wrong peer")
    print("READER_BUILD", json.dumps(dict(cpu=cpu, python=platform.python_version(), packages=packages,
          spider=digest(binary.read_bytes()), runner=digest(Path(__file__).read_bytes()), copies=COPIES)))
    for kind in CASES:
        measure(binary, kind)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
