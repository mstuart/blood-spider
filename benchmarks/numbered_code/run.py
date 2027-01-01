"""Offline comparison of numbered source tables in extracted Markdown.

--verify checks inputs, saved parse evidence and scoring using only the standard
library. --replay also reruns both binaries, Trafilatura and the Markdown parser.
"""

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from html import escape
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from prose_tables.run import COMMAND, PACKAGES, PEERS, READERS, canonical, decode, unique
from webmain.run import digest, engine, plain, require, tokens

LEAD = "The editor displays the original file inside a separate panel. Each line has a permanent address for review."
TAIL = "The export keeps the original spacing so readers can copy the file into their projects."


@dataclass
class Page:
    html: str
    code: str | None
    text: str


def table(cells):
    rows = "".join(
        f'<tr><th id="L{i}"><a href="#L{i}">{i}</a></th><td>{cell}</td></tr>'
        for i, cell in enumerate(cells, 1)
    )
    return ('<table class="code"><thead><tr><th class="lineno">Line</th><th></th></tr></thead>'
            f'<tbody>{rows}</tbody></table>')


def article(body, code=None):
    return Page(f"<article><p>{LEAD}</p>{body}<p>{TAIL}</p></article>",
                code, f"{LEAD}\n{code or ''}\n{TAIL}")


def fixtures():
    # Every TD contributes one LF, even the final empty row. HTML encoding
    # and syntax highlighting are presentation only, never part of the gold.
    file = 'def labels(values):\n\tfor x in values:\n\t\tif x < 4:\n\t\t\tyield "a & b"  \n\n'
    loop = 'def copy_pair(out, value):\n    out.append(value)\n\n    out.append(value)\n'
    fence = 'A paragraph introducing a Markdown example.\n````\n# Still part of the file\n````\nEnd of example.\n'

    def listing(source):
        return table(map(escape, source.splitlines()))

    code = listing(loop)
    buttons = table(f"<button>{label}</button>" for label in
                    ("Open the previous file", "Jump to the next file", "Go back to the file list"))
    return {
        "preview": Page(f'<div id="preview" class="searchable">{listing(file)}</div>', file, file),
        "article": article(code, loop),
        "literal_fence": article(listing(fence), fence),
        "highlighted": article(code.replace("def ", '<span class="kw">def</span> '), loop),
        "menu": article(f"<nav>{code}</nav>"),
        "buttons": article(buttons),
    }


def parse(md, status, parser):
    blocks = [t.content for t in parser.parse(md) if t.type in ("fence", "code_block")]
    return dict(status=status, markdown=md, blocks=blocks, text=plain(md, parser))


def score(case, parsed, native):
    require(parsed.keys() == {"status", "markdown", "blocks", "text"}, "wrong evidence")
    md, blocks, text, status = (parsed[k] for k in ("markdown", "blocks", "text", "status"))
    require(isinstance(md, str) and isinstance(text, str), "wrong text type")
    require(isinstance(blocks, list) and all(isinstance(b, str) for b in blocks), "wrong blocks")
    require(status in ("ok", "empty") or (native and status == "error"), "wrong status")
    require((status == "ok") == bool(md) and (md or not (blocks or text)), "inconsistent output")
    ordered = tokens(text) == tokens(case.text)
    # Controls require the surrounding paragraphs and no code block. An
    # empty result cannot earn credit just for excluding the widget.
    exact = blocks == [case.code] if case.code is not None else None
    return dict(ordered_words=ordered, exact_code=exact,
                passed=ordered and (exact if case.code is not None else not blocks))


def report(pages, builds, evidence):
    require(builds.keys() == {"before", "after"} and evidence.keys() == pages.keys(), "wrong inputs")
    scores = {}
    for name, case in pages.items():
        require(evidence[name].keys() == set(READERS), "wrong readers")
        scores[name] = {reader: score(case, parsed, reader in builds)
                        for reader, parsed in evidence[name].items()}
    for reader, build in builds.items():
        require(build.keys() == {"version", "sha256", "exit"}, "wrong build")
        require(re.fullmatch(r"spider \d+\.\d+\.\d+[-+.\w]*", build["version"]), "wrong version")
        require(re.fullmatch("[0-9a-f]{64}", build["sha256"]), "wrong binary hash")
        failed = any(row[reader]["status"] != "ok" for row in evidence.values())
        require(type(build["exit"]) is int and build["exit"] == int(failed), "wrong exit")
    sources = ["numbered_code/run.py", "prose_tables/run.py", "webmain/run.py"]
    body = dict(source_sha256={p: digest((HERE.parent / p).read_bytes()) for p in sources},
                command=COMMAND, options=PEERS, packages=PACKAGES, builds=builds,
                expected={name: dict(html_sha256=digest(case.html), code=case.code, text=case.text)
                          for name, case in pages.items()}, scores=scores, evidence=evidence)
    return {**body, "report_sha256": digest(canonical(body))}


def measure(pages, binaries):
    require({name: version(name) for name in PACKAGES} == PACKAGES, f"expected {PACKAGES}")
    from trafilatura import extract

    parser = engine()
    data = "".join(json.dumps(p.html) + "\n" for p in pages.values()).encode()
    builds, evidence = {}, {name: {} for name in pages}
    for reader, binary in binaries.items():
        binary = binary.resolve(strict=True)
        label = subprocess.check_output([binary, "--version"], timeout=10).decode().strip()
        proc = subprocess.run([binary, *COMMAND], input=data, capture_output=True, timeout=60)
        builds[reader] = dict(version=label, sha256=digest(binary.read_bytes()), exit=proc.returncode)
        for name, (md, status) in zip(pages, decode(proc, len(pages))):
            evidence[name][reader] = parse(md, status, parser)
    for reader, options in PEERS.items():
        for name, case in pages.items():
            md = extract(case.html, **options) or ""
            evidence[name][reader] = parse(md, "ok" if md else "empty", parser)
    return report(pages, builds, evidence)


def verify(path, pages):
    saved = json.loads(path.read_bytes(), object_pairs_hook=unique)
    expected = report(pages, saved["builds"], saved["evidence"])
    require(canonical(expected) == canonical(saved), "report changed")
    return saved


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    for name in ("measure", "verify", "replay"):
        action.add_argument("--" + name, type=Path, metavar="REPORT")
    cli.add_argument("--before", type=Path)
    cli.add_argument("--after", type=Path)
    args = cli.parse_args()
    pages = fixtures()
    if args.verify or args.replay:
        result = verify(args.verify or args.replay, pages)
    if not args.verify:
        if not args.before or not args.after:
            cli.error("--before and --after are required to measure or replay")
        measured = measure(pages, {"before": args.before, "after": args.after})
        if args.replay:
            require(measured == result, "replay differs from report")
        else:
            result = measured
            with args.measure.open("x", encoding="utf-8") as out:
                json.dump(result, out, indent=2)
                out.write("\n")
    for reader in READERS:
        rows = [scores[reader] for scores in result["scores"].values()]
        code = [row["exact_code"] for row in rows if row["exact_code"] is not None]
        controls = [row["passed"] for row in rows if row["exact_code"] is None]
        ordered = sum(row["ordered_words"] for row in rows)
        print(f"{reader}: exact code {sum(code)}/{len(code)}, ordered words {ordered}/{len(rows)}, "
              f"controls {sum(controls)}/{len(controls)}")


if __name__ == "__main__":
    main()
