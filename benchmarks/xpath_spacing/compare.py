#!/usr/bin/env python3
"""Compare native XPath whitespace handling with lxml on synthetic HTML."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


VERSIONS = {"before": "spider 0.60.0", "current": "spider 0.61.0"}
LXML_VERSIONS = ("6.1.1", "6.2.1")
SPACES = ("", " ", "\t", "\n", "\r", " \t\r\n")
# Each XPath expression runs on every document in its group.
DIMENSIONS = {"predicate": (60, 3), "repair": (12, 2), "projection": (12, 2), "blank": (26, 2)}
# Pin the ordered documents, expressions and lxml values for offline verification.
REFERENCE = "0a071bf2616f7d6444d0e0b30cb62238abba1526bfdac97fdd2ebe355b7adbec"


def expressions(space):
    def call(name, args=""):
        return f"{name}{space}({space}{args}{space})"

    text = call("text")
    norm = call("normalize-space", text)
    visible = call("not", "@hidden")
    last = call("last")
    contains = call("contains", f"{norm}, 'A B'")
    starts = call("starts-with", "., 'A  '")
    spaces = call("contains", "., '  '")
    yield f"//p[{last}]/@id"
    yield f"//p[{visible}]/@id"
    yield f"//p[{text}='A  B']/@id"
    yield f"//p[{call('normalize-space')}='A B']/@id"
    yield f"//p[{spaces}]/@id"
    yield f"//p[{starts}]/@id"
    yield f"//p[{visible}][{text}='A  B']/@id"
    yield f"(//p[{visible}])[{last}]/@id"
    yield f"//p[{contains}][{starts}]/@id"
    yield f"//p[{norm}='A B'][{last}]/@id | //p[{text}='text ( ) | last ( )']/@id"


def page(blocks):
    return '<html><body>' + ''.join(blocks) + '</body></html>'


def groups():
    blocks = ['<p id=a>A  B</p>', '<p id=b>A B</p>', '<p id=c hidden>A  B</p>',
              '<p id=d>text ( ) | last ( )</p>']
    yield "predicate", [page(blocks), page(blocks[::-1]), page(blocks[:3])], [
        query for space in SPACES for query in expressions(space)
    ]

    values = ["x\ry", "x\r\ny", "x\ny", "x&#13;y", "x&#13;&#10;y", "x&#10;y"]
    nodes = [f'<p id="p{i}" class="{v}" title="{v}">{v}</p>' for i, v in enumerate(values)]
    yield "repair", [page(nodes), page(nodes[::-1])], [
        f"//p[{target}='{value}']/@id"
        for target in (".", "text()", "@title", "@class") for value in values[:3]
    ]

    values = [" ", "   ", "\t", "\n", " \n ", "&#9;", "&#32; ", "&#13;", "\r\n  ",
              "&#10;&#9;", "\t\n  ", "&nbsp;", "x  y", "&amp;#9;"]
    leaves = [f"<p id='p{i}'>{v}</p>" for i, v in enumerate(values)]
    literals = [" ", "   ", "\t", "\n", " \n ", "  ", "\r", "\n  ", "\n\t", "\t\n  ",
                "\xa0", "x  y", "&#9;"]
    yield "blank", [page(leaves), page(leaves[::-1])], [
        f"//p[{target}='{literal}']/@id" for target in ("text()", ".") for literal in literals
    ]

    # A single selected text node per owner keeps XPath node lists comparable
    # to Spider's one-string-per-element output. A swapped projection fails.
    labels = ["<p>Oak<b>extra</b></p><section><b>North</b></section>",
              "<p>Pine<b>extra</b></p><section><b>South</b></section>"]
    yield "projection", [page(labels), page(labels[::-1])], [
        f"//{tag}{s}{axis}{s}text{s}({s})"
        for s in SPACES for tag, axis in (("p", "/"), ("section", "//"))
    ]


def invoke(binary, *args, stdin=None):
    result = subprocess.run([binary, *args], input=stdin, capture_output=True, encoding="utf-8", timeout=10)
    if result.returncode == 0:
        return result.stdout
    # batch emits no diagnostic for an invalid selector. A query plan names
    # the failing operation, so distinguish XPath errors from other failures.
    if result.returncode == 2 and not result.stdout:
        if args[0] == "batch" and not result.stderr:
            return None
        if args[0] == "query" and "ExtractError.XPath" in result.stderr:
            return None
    raise ValueError(f"{binary} {args!r} exited {result.returncode} {result.stderr!r}")


def select(binary, group, documents, query, folder):
    if group == "projection":
        plan = folder / "plan.json"
        page = folder / "page.html"
        plan.write_text(json.dumps({"steps": [{"xpath": query}]}), encoding="utf-8")
        results = []
        for document in documents:
            page.write_bytes(document.encode())
            out = invoke(binary, "query", page, "--query", plan)
            if out is None:
                results.append(None)
                continue
            frame = json.loads(out)
            if frame != {"count": len(frame["values"]), "values": frame["values"]}:
                raise ValueError(f"invalid projection result for {query!r}")
            results.append(frame["values"])
        return results

    flags = ["--repair-html"] if group in ("repair", "blank") else []
    frames = "".join(json.dumps(doc) + "\n" for doc in documents)
    out = invoke(binary, "batch", "xpath", query, *flags, stdin=frames)
    if out is None:
        return [None] * len(documents)
    results = []
    for line in out.splitlines():
        frame = json.loads(line)
        if frame.get("ok") is not True:
            raise ValueError(f"failed batch frame for {query!r} {frame!r}")
        results.append(frame["values"])
    return results


def reference_digest(rows):
    fixtures = [(name, docs, queries) for name, docs, queries in groups()]
    values = [row["lxml"] for row in rows]
    return sha256(json.dumps([fixtures, values], separators=(",", ":")).encode()).hexdigest()


def measure(binaries, versions_expected=VERSIONS):
    import lxml
    from lxml import html

    if lxml.__version__ not in LXML_VERSIONS:
        raise ValueError(f"expected lxml from {LXML_VERSIONS}, got {lxml.__version__}")
    versions = {"lxml": lxml.__version__}
    for role, path in binaries.items():
        versions[role] = invoke(path, "--version").strip()
        if versions[role] != versions_expected[role]:
            raise ValueError(f"{path} must report {versions_expected[role]}")
    rows = []
    with TemporaryDirectory() as tmp:
        for group, documents, queries in groups():
            roots = [html.document_fromstring(doc) for doc in documents]
            for query in queries:
                row = {"group": group, "xpath": query, "lxml": [root.xpath(query) for root in roots]}
                for role, path in binaries.items():
                    row[role] = select(path, group, documents, query, Path(tmp))
                rows.append(row)
    return {"versions": versions, "rows": rows}


def summarize(report, versions_expected=VERSIONS):
    versions = report["versions"]
    roles = ("before", "current") if "before" in versions else ("current",)
    expected_versions = {"lxml": versions["lxml"], **{r: versions_expected[r] for r in roles}}
    if versions["lxml"] not in LXML_VERSIONS or versions != expected_versions:
        raise ValueError(f"unexpected versions {versions!r}")
    rows = report["rows"]
    if not isinstance(rows, list) or len(rows) != sum(count for count, _ in DIMENSIONS.values()):
        raise ValueError("unexpected number of selector rows")
    if reference_digest(rows) != REFERENCE:
        raise ValueError("fixtures or lxml reference values changed")
    totals = {role: {} for role in roles}
    index = 0
    for name, docs, queries in groups():
        if (len(queries), len(docs)) != DIMENSIONS[name]:
            raise ValueError(f"incorrect {name} dimensions")
        for role in roles:
            totals[role][name] = dict(agree=0, mismatch=0, rejected=0)
        for query in queries:
            row = rows[index]
            index += 1
            if set(row) != {"group", "xpath", "lxml", *roles} or (row["group"], row["xpath"]) != (name, query):
                raise ValueError(f"incorrect selector or result keys in row {index}")
            for role in roles:
                observed = row[role]
                if not isinstance(observed, list) or len(observed) != len(docs):
                    raise ValueError(f"incorrect {role} frame count in row {index}")
                for actual, expected in zip(observed, row["lxml"], strict=True):
                    if actual is None:
                        status = "rejected"
                    elif isinstance(actual, list) and all(isinstance(v, str) for v in actual):
                        status = "agree" if actual == expected else "mismatch"
                    else:
                        raise ValueError(f"invalid {role} values in row {index}")
                    totals[role][name][status] += 1
    for counts in totals.values():
        counts["all"] = {key: sum(row[key] for row in counts.values()) for key in ("agree", "mismatch", "rejected")}
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, nargs="?")
    parser.add_argument("--before", type=Path, help="also measure Spider 0.60.0")
    parser.add_argument("--output", type=Path, help="write raw results and counts to JSON")
    parser.add_argument("--verify", type=Path, help="check a saved comparison without lxml or Spider")
    args = parser.parse_args()
    if args.verify:
        if args.binary or args.before or args.output:
            parser.error("--verify takes only the saved report path")
        report = json.loads(args.verify.read_text(encoding="utf-8"))
        totals = summarize(report)
        saved = json.dumps(report["totals"], sort_keys=True)
        if set(report) != {"versions", "rows", "totals"} or saved != json.dumps(totals, sort_keys=True):
            raise ValueError("saved totals disagree with the recorded selections")
    else:
        if not args.binary:
            parser.error("supply a Spider binary or --verify FILE")
        paths = {"before": args.before.resolve(strict=True)} if args.before else {}
        paths["current"] = args.binary.resolve(strict=True)
        # Offline reports stay pinned to the two builds in this comparison.
        # CI also checks the live checkout as the package version advances.
        pins = VERSIONS.copy()
        if not args.output and not args.before:
            package = Path(__file__).resolve().parents[2] / "package.blood"
            line = next(line for line in package.read_text().splitlines() if line.strip().startswith("version:"))
            pins["current"] = "spider " + line.split('"')[1]
        report = measure(paths, pins)
        totals = report["totals"] = summarize(report, pins)
        if args.output:
            with args.output.open("x", encoding="utf-8") as output:
                output.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"versions": report["versions"], "totals": totals}, indent=2))
    current = totals["current"]["all"]
    if current["rejected"] or current["mismatch"]:
        raise ValueError("current Spider results differ from lxml")


if __name__ == "__main__":
    try:
        main()
    except (ImportError, OSError, KeyError, TypeError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(f"comparison failed: {error}")
