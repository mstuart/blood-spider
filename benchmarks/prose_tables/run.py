"""Compare two local Spider builds and Trafilatura on synthetic article tables.

--verify checks the fixture identities, report integrity and count bounds using
only the standard library. --replay repeats extraction and checks every result.
"""

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from webmain.run import digest, engine, ngrams, require, tokens

COMMAND = ["batch", "prose", "--markdown", "--large-file"]
OPTIONS = {"output_format": "markdown", "include_comments": False}
PACKAGES = {"trafilatura": "2.4.0", "markdown-it-py": "4.0.0", "mdurl": "0.1.2", "lxml": "6.2.1"}
PEERS = {"trafilatura": OPTIONS, "trafilatura_links": {**OPTIONS, "include_links": True}}
READERS = ("before", "after", *PEERS)
LEAD = (
    "The county reopened the road after the morning fog lifted. Volunteers at each lookout "
    "recorded the distance they could see across the valley before the first bus arrived. "
    "The figures below come from the same group of observers who surveyed the pass last winter."
)
TAIL = (
    "The weather office will check these observations against the readings from its new "
    "instruments. The next survey will start when the ferry returns in spring."
)


@dataclass
class Page:
    html: str
    words: list
    markers: set
    heads: list
    links: set
    body: list

    def expected(self):
        return dict(html_sha256=digest(self.html), words=len(self.words), cells=len(self.markers),
                    links=len(self.links), columns=len(self.heads), data_rows=len(self.body))


def page(height, linked=False, wrapper=None):
    # Height includes one header row. Each cell has one distinct identifying
    # token. The full text, including repeated words, also counts toward recall.
    heads = ["Station", "Reading"] if linked else ["North", "South", "East", "West"]
    header = "<tr>" + "".join(f"<th>{h}</th>" for h in heads) + "</tr>"
    rows, cells, markers, links = [], heads.copy(), heads.copy(), set()
    expected = []
    for i in range(1, height):
        if linked:
            label, value = f"Site{i:03}", str(1000 + i)
            url = f"https://example.invalid/stations/{i}"
            text = f"Morning observers recorded {value} metres of visibility."
            rows.append(f'<tr><th><a href="{url}">{label}</a></th><td>{text}</td></tr>')
            cells.extend([label, text])
            markers.extend([label, value])
            links.add((label, url))
            expected.append([(label, ((label, url),)), (text, ())])
        else:
            values = [str(10000 + 4 * i + j) for j in range(4)]
            rows.append("<tr>" + "".join(f"<td>{v}</td>" for v in values) + "</tr>")
            cells.extend(values)
            markers.extend(values)
            expected.append([(value, ()) for value in values])
    body = "".join(rows)
    grid = f"<thead>{header}</thead><tbody>{body}</tbody>" if linked else header + body
    table = f"<table>{grid}</table>"
    if wrapper == "roles":
        table = (table.replace("<table>", '<table role="table">').replace("<tr>", '<tr role="row">')
                 .replace("<td>", '<td role="cell">').replace("<th>", '<th role="columnheader">'))
    if wrapper in ("nav", "preview"):
        table = f"<nav>{table}</nav>" if wrapper == "nav" else f'<div class="preview">{table}</div>'
        cells, markers, heads, links, expected = [], [], [], set(), []
    article = f"<p>{LEAD}</p>{table}<p>{TAIL}</p>"
    if wrapper == "authored":
        article = f'<div class="markdown-body">{article}</div>'
    return Page(f"<article>{article}</article>", tokens(" ".join([LEAD, *cells, TAIL])),
                set(tokens(" ".join(markers))), heads, links, expected)


def fixtures():
    return {
        "linked_77x2": page(77, linked=True),
        "numeric_4843x4": page(4843),
        "small_3x4": page(3),
        "authored_3x2": page(3, linked=True, wrapper="authored"),
        "navigation": page(3, linked=True, wrapper="nav"),
        "roles_12x4": page(12, wrapper="roles"),
        "preview_12x4": page(12, wrapper="preview"),
    }


def rendered_grid(tree):
    # Only credit rows in a single rectangular Markdown table. Preserve link
    # labels and destinations in their cells, including duplicates.
    tables = tree.findall(".//table")
    if len(tables) != 1 or [part.tag for part in tables[0]] != ["thead", "tbody"]:
        return [], []
    header, body = tables[0]
    if len(header) != 1:
        return [], []

    def cells(row, tag):
        if row.tag != "tr" or any(c.tag != tag or "rowspan" in c.attrib or "colspan" in c.attrib for c in row):
            return []
        return [(" ".join(c.text_content().split()),
                 tuple((a.text_content(), a.get("href")) for a in c.iter("a"))) for c in row]

    return cells(header[0], "th"), [cells(row, "td") for row in body]


def score(case, md, status, parser):
    from lxml import html

    tree = html.fragment_fromstring(parser.render(md), create_parent=True,
                                   parser=html.HTMLParser(no_network=True))
    words = tokens(" ".join(tree.itertext()))
    links = {(a.text_content(), a.get("href")) for a in tree.iter("a")}
    # A pipe-delimited line without a valid separator remains a paragraph.
    heads = [h.text_content() for h in tree.findall(".//table/thead/tr/th")]
    return counts(case, md, status, words, links, heads, *rendered_grid(tree))


def counts(case, md, status, words, links, heads, header=(), body=()):
    # A four-gram cannot connect a station to its value across three fixed
    # words. Compare both the full token stream and the actual cell boundaries.
    exact_rows = sum(want == got for want, got in zip(case.body, body))
    exact_table = (bool(case.heads) and heads == case.heads and header == [(h, ()) for h in case.heads]
                   and exact_rows == len(case.body) == len(body))
    row = dict(status=status, markdown_sha256=digest(md), cells=len(case.markers.intersection(words)),
               links=len(case.links & links), table_header=bool(heads) and heads == case.heads,
               ordered_words=words == case.words, exact_rows=exact_rows, exact_table=exact_table)
    for n, key in [(1, "words"), (4, "four")]:
        want, got = ngrams(case.words, n), ngrams(words, n)
        row["missing_" + key] = sum((want - got).values())
        row["extra_" + key] = sum((got - want).values())
    return row


def decode(proc, count):
    lines = proc.stdout.splitlines()
    require(len(lines) == count, "wrong batch length")
    outputs = []
    for line in lines:
        item = json.loads(line, object_pairs_hook=unique)
        if "error" in item:
            require(item.keys() == {"ok", "error"} and item["ok"] is False, "bad batch error")
            outputs.append(("", "error"))
        else:
            require(item.keys() == {"ok", "markdown"}, "wrong batch fields")
            md = item["markdown"]
            require(isinstance(md, str) and item["ok"] is bool(md), "bad batch reply")
            outputs.append((md, "ok" if md else "empty"))
    require(proc.returncode == int(any(status != "ok" for _, status in outputs)), "wrong batch exit")
    return outputs


def measure(pages, binaries):
    require({name: version(name) for name in PACKAGES} == PACKAGES, f"expected {PACKAGES}")
    from trafilatura import extract

    parser = engine()
    data = "".join(json.dumps(p.html) + "\n" for p in pages.values()).encode()
    builds, rows = {}, {name: {} for name in pages}
    for reader, binary in binaries.items():
        binary = binary.resolve(strict=True)
        label = subprocess.check_output([binary, "--version"], timeout=10).decode().strip()
        proc = subprocess.run([binary, *COMMAND], input=data, capture_output=True, timeout=60)
        builds[reader] = dict(version=label, sha256=digest(binary.read_bytes()), exit=proc.returncode)
        for name, (md, status) in zip(pages, decode(proc, len(pages))):
            rows[name][reader] = score(pages[name], md, status, parser)
    for reader, options in PEERS.items():
        for name, case in pages.items():
            md = extract(case.html, **options) or ""
            rows[name][reader] = score(case, md, "ok" if md else "empty", parser)
    return report(pages, builds, rows)


def validate(case, row, native):
    keys = {"cells", "links", "missing_words", "extra_words", "missing_four", "extra_four", "exact_rows"}
    flags = {"table_header", "ordered_words", "exact_table"}
    require(row.keys() == keys | flags | {"status", "markdown_sha256"}, "wrong fields")
    require(all(type(row[k]) is int and row[k] >= 0 for k in keys), "invalid count")
    require(all(type(row[k]) is bool for k in flags), "invalid flag")
    require(re.fullmatch("[0-9a-f]{64}", row["markdown_sha256"]), "invalid output hash")
    n = len(case.words)
    hit = n - row["missing_words"]
    four = n - 3 - row["missing_four"]
    require(0 <= hit <= n and 0 <= four <= max(0, hit - 3), "impossible match count")
    require(four + row["extra_four"] == max(0, hit + row["extra_words"] - 3), "wrong output size")
    require(row["links"] <= min(len(case.links), row["cells"]), "impossible link count")
    require(len(case.markers) - row["missing_words"] <= row["cells"] <= min(hit, len(case.markers)),
            "impossible cell count")
    require(not row["table_header"] or 0 < len(case.heads) <= row["cells"], "impossible header")
    exact = row["exact_rows"]
    require(exact <= len(case.body) and (exact + int(row["table_header"])) * len(case.heads) <= row["cells"],
            "impossible row count")
    require(not case.links or exact <= row["links"], "missing row links")
    require(not row["exact_table"] or (row["table_header"] and exact == len(case.body)), "impossible table")
    require(not row["ordered_words"] or (hit == n and four == n - 3 and row["extra_words"] == 0),
            "impossible ordered match")
    status = row["status"]
    require(status in ("ok", "empty") or (native and status == "error"), "invalid status")
    require((status == "ok") == (row["markdown_sha256"] != digest("")), "wrong status")
    require(status == "ok" or not (hit or row["extra_words"]), "words on failure")


def canonical(data):
    return json.dumps(data, sort_keys=True, allow_nan=False)


def report(pages, builds, rows):
    require(builds.keys() == {"before", "after"} and rows.keys() == pages.keys(), "wrong inputs")
    for name, case in pages.items():
        require(rows[name].keys() == set(READERS), "wrong readers")
        for reader, row in rows[name].items():
            validate(case, row, reader in builds)
    for reader, build in builds.items():
        require(build.keys() == {"version", "sha256", "exit"}, "wrong build fields")
        require(re.fullmatch(r"spider \d+\.\d+\.\d+[-+.\w]*", build["version"]), "wrong version")
        require(re.fullmatch("[0-9a-f]{64}", build["sha256"]), "invalid binary hash")
        failed = any(case[reader]["status"] != "ok" for case in rows.values())
        require(type(build["exit"]) is int and build["exit"] == int(failed), "inconsistent exit")
    body = dict(runner_sha256=digest(Path(__file__).read_bytes()), command=COMMAND,
                scorer_sha256=digest((HERE.parent / "webmain/run.py").read_bytes()),
                builds=builds, packages=PACKAGES, options=PEERS,
                expected={name: case.expected() for name, case in pages.items()}, rows=rows)
    return {**body, "report_sha256": digest(canonical(body))}


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate JSON key")
    return dict(pairs)


def verify(path, pages):
    saved = json.loads(path.read_bytes(), object_pairs_hook=unique)
    expected = report(pages, saved["builds"], saved["rows"])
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
        saved = verify(args.verify or args.replay, pages)
    if not args.verify:
        if not args.before or not args.after:
            cli.error("--before and --after are required to measure or replay")
        result = measure(pages, {"before": args.before, "after": args.after})
        if args.replay:
            require(result == saved, "replay differs from report")
        else:
            with args.measure.open("x", encoding="utf-8") as out:
                json.dump(result, out, indent=2)
                out.write("\n")
    print(f"Checked {len(pages)} generated pages across {len(READERS)} readers")


if __name__ == "__main__":
    main()
