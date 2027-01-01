"""Check Office Math in temporary Word files, optionally comparing two local readers."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from documents import W, archive, relations, run

M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
MAIN = "word/document.xml"


def fixture(file, body, **parts):
    parts[MAIN] = f'<w:document xmlns:w="{W}" xmlns:m="{M}"><w:body>{body}</w:body></w:document>'
    archive(file, MAIN, parts)


def runs(*tokens):
    return "".join(f"<m:r><m:t>{token}</m:t></m:r>" for token in tokens)


def equation(body):
    return f"<m:oMath>{body}</m:oMath>"


def check(file):
    def read(body, status=0):
        fixture(file, body)
        return run("read", file, status=status)

    fraction = f"""<m:f><m:fPr><m:type m:val="bar"/></m:fPr>
        <m:num>{runs(1)}</m:num><m:den>{runs(8)}</m:den></m:f>"""
    sub = f"<m:sSub><m:e>{runs('x')}</m:e><m:sub>{runs('i')}</m:sub></m:sSub>"
    power = f"<m:sSup><m:e>{runs('a+b')}</m:e><m:sup>{runs(2)}</m:sup></m:sSup>"
    both = f"<m:sSubSup><m:e>{runs('y')}</m:e><m:sub>{runs(0)}</m:sub><m:sup>{runs(2)}</m:sup></m:sSubSup>"
    body = f"""<w:p><w:r><w:t>Pay USD </w:t></w:r>{equation(runs(125))}<w:r><w:t> today.</w:t></w:r></w:p>
        <w:p><w:del>{equation(runs(900))}</w:del><w:ins>{equation(fraction)}</w:ins></w:p>
        <w:p><m:oMathPara>{equation(sub)}{equation(power)}{equation(both)}</m:oMathPara></w:p>
        <w:p><m:oMath><w:moveFrom>{runs("old")}</w:moveFrom><w:moveTo>{runs("new")}</w:moveTo></m:oMath></w:p>"""
    report = read(body)
    assert report["text"] == "Pay USD 125 today.\n\n(1/8)\n\nx_{i}\n(a+b)^{2}\ny_{0}^{2}\n\nnew"
    assert not report["issues"] and all("Office Math" in b["reason"] for b in report["blocks"])

    nested = runs(3)
    for _ in range(9):
        nested = f"<m:sSup><m:e>{nested}</m:e><m:sup>{runs(2)}</m:sup></m:sSup>"
    root = f"<m:rad><m:e>{runs('private')}</m:e></m:rad>"
    omitted = [
        root,
        fraction.replace("bar", "noBar"),
        fraction.replace(runs(8), ""),
        fraction.replace("</m:den>", "</m:den><m:den/>"),
        sub.replace("<m:sub>", "<m:sup>").replace("</m:sub>", "</m:sup>"),
        nested,
    ]
    # Decline the entire expression, keep the surrounding text and flag
    # each affected paragraph once. Never expose a deleted or moved value.
    bad = "".join(
        f"<w:p><w:r><w:t>See </w:t></w:r>{equation(runs(42) + x)}<w:r><w:t>.</w:t></w:r></w:p>"
        for x in omitted
    )
    deleted = f"<w:p><w:del>{equation(root)}</w:del></w:p>"
    report = read(deleted + bad + f"<w:p>{equation(root)}{equation(root)}</w:p>", status=1)
    assert report["issues"] == [
        f"{MAIN}#w:p[{i}] unsupported Office Math layout" for i in range(2, len(omitted) + 3)
    ]
    assert [b["text"] for b in report["blocks"]] == ["See [unsupported equation]."] * len(omitted) + [
        "[unsupported equation] [unsupported equation]"
    ]
    assert all(b["confidence"] == 35 for b in report["blocks"])

    note = "word/footnotes.xml"
    ref = '<w:p><w:r><w:footnoteReference w:id="3"/></w:r></w:p>'
    fixture(
        file,
        ref,
        **{
            "word/_rels/document.xml.rels": relations(("footnotes", "footnotes.xml")),
            note: f"""<w:footnotes xmlns:w="{W}" xmlns:m="{M}">
            <w:footnote w:id="3"><w:p>{equation(fraction)}</w:p></w:footnote>
            <w:footnote w:id="4"><w:p>{equation(root)}</w:p></w:footnote></w:footnotes>""",
        },
    )
    (block,) = run("read", file)["blocks"]
    assert (block["text"], block["note"], block["reference"]) == ("(1/8)", "footnote", MAIN + "#w:p[1]")
    # Equation-only paragraphs still count against the shared block limit.
    read("".join(f"<w:p>{equation(runs(i))}</w:p>" for i in range(10001)), status=2)


def table(file):
    def row(*cells):
        return "<w:tr>" + "".join(f"<w:tc><w:p>{cell}</w:p></w:tc>" for cell in cells) + "</w:tr>"

    def text(value):
        return f'<w:r><w:t xml:space="preserve">{value}</w:t></w:r>'

    rows = row(*(text(label) for label in ("Route", "Cases", "Range", "Control")))
    expected = []
    for i in range(1, 13):
        lane = f"Lane-{i}"
        quantity = str(825 + i)
        bounds = [str(100 + i), "≤", "x", "≤", str(210 + i)]
        control = str(500 + i)
        rows += row(
            text(lane), equation(runs(quantity)), equation(runs(*bounds)) + text(" kg"), text(control)
        )
        expected.append([lane, quantity, "".join(bounds) + "kg", control])
    grid = '<w:gridCol w:w="2100"/>' * 4
    types = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
      <Default Extension="xml" ContentType="application/xml"/>
      <Override PartName="/word/document.xml"
        ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
      </Types>"""
    fixture(file, f"<w:tbl><w:tblGrid>{grid}</w:tblGrid>{rows}</w:tbl>", **{"[Content_Types].xml": types})
    return expected


def score(rows, expected):
    counts = [0, 0, 0]
    for row, reference in zip(rows, expected, strict=True):
        assert len(row) == 4 and row[0] == reference[0], row
        for i, value in enumerate(row[1:]):
            counts[i] += "".join(value.split()) == reference[i + 1]
    return dict(zip(("quantity", "range", "control"), counts, strict=True))


def cells(report):
    assert not report["issues"]
    grid = {}
    for block in report["blocks"]:
        pos = (block["row"], block["column"])
        assert block["table"] == 1 and pos not in grid
        assert block["location"] == f"{MAIN}#w:p[{(pos[0] - 1) * 4 + pos[1]}]"
        grid[pos] = block["text"]
    return [[grid.get((row, col), "") for col in range(1, 5)] for row in range(2, 14)]


def compare(file, args):
    expected = table(file)
    results = {"current": score(cells(run("read", file)), expected)}
    if args.previous:
        old = subprocess.check_output(
            [sys.executable, "-B", "-m", "spider_extract", "read", file], cwd=args.previous, timeout=20
        )
        results["previous"] = score(cells(json.loads(old)), expected)
    if args.peers_python:
        program = """import docx, json, sys
doc = docx.Document(sys.argv[1])
print(json.dumps([docx.__version__, [[c.text for c in r.cells] for r in doc.tables[0].rows[1:]]]))"""
        version, rows = json.loads(
            subprocess.check_output([args.peers_python, "-IBc", program, file], timeout=15)
        )
        results[f"python-docx {version}"] = score(rows, expected)
        version = subprocess.check_output(["pandoc", "--version"], text=True, timeout=5).splitlines()[0]
        plain = subprocess.check_output(["pandoc", file, "-t", "plain", "--wrap=none"], text=True, timeout=15)
        rows = [line.split() for line in plain.splitlines() if line.strip().startswith("Lane-")]
        results[version] = score([[r[0], r[1], "".join(r[2:-1]), r[-1]] for r in rows], expected)
    print(json.dumps(results, indent=2))
    assert results["current"] == {"quantity": 12, "range": 12, "control": 12}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, help="trusted earlier Spider checkout")
    parser.add_argument("--peers-python", type=Path, help="Python with python-docx, plus pandoc on PATH")
    options = parser.parse_args()
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "equations.docx"
        check(path)
        compare(path, options)
