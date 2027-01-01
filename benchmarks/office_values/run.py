"""Compare two Spider readers on generated office files or verify a saved report offline."""

import argparse
import hashlib
import json
import re
import subprocess
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PACKAGES = dict(line.split("==") for line in (HERE / "requirements.txt").read_text().splitlines())
PANDOC = "pandoc 3.1.11.1"
SPIDERS = ("before", "after")
COLUMNS = ["Sample", "Scale", "Compound", "Tolerance", "Control"]
# Literal Unicode targets, independent of the run formatting in write_word.
WORD = [
    COLUMNS,
    ["Batch-1", "10⁻¹ m²", "CH₄", "101±1mm", "201"],
    ["Batch-2", "10⁺² m²", "C₂H₆", "102±2mm", "202"],
    ["Batch-3", "10⁻³ m²", "C₃H₈", "103±3mm", "203"],
    ["Batch-4", "10⁺⁴ m²", "C₄H₁₀", "104±4mm", "204"],
    ["Batch-5", "10⁻⁵ m²", "C₅H₁₂", "105±5mm", "205"],
    ["Batch-6", "10⁺⁶ m²", "C₆H₁₄", "106±6mm", "206"],
    ["Batch-7", "10⁻⁷ m²", "C₇H₁₆", "107±7mm", "207"],
    ["Batch-8", "10⁺⁸ m²", "C₈H₁₈", "108±8mm", "208"],
    ["Batch-9", "10⁻⁹ m²", "C₉H₂₀", "109±9mm", "209"],
    ["Batch-10", "10⁺¹⁰ m²", "C₁₀H₂₂", "110±10mm", "210"],
    ["Batch-11", "10⁻¹¹ m²", "C₁₁H₂₄", "111±11mm", "211"],
    ["Batch-12", "10⁺¹² m²", "C₁₂H₂₆", "112±12mm", "212"],
]
RANGES = {"Orders": {"A4": "A4:C5", "A7": "A7:C7"}, "Control": {}}
SHEET = {
    "Orders!A1": ["7", "literal"],
    "Orders!B1": ["8", "literal"],
    "Orders!C1": ["9", "literal"],
    "Orders!A2": ["4", "literal"],
    "Orders!B2": ["5", "literal"],
    "Orders!C2": ["6", "literal"],
    "Orders!A4": ["0", "array"],
    "Orders!B4": ["0", "array"],
    "Orders!C4": ["0", "array"],
    "Orders!D4": ["0", "literal"],
    "Orders!A5": ["0", "array"],
    "Orders!B5": ["0", "array"],
    "Orders!C5": ["0", "array"],
    "Orders!D5": ["7", "formula"],
    "Orders!A7": ["14", "array"],
    "Orders!B7": ["16", "array"],
    "Orders!C7": ["18", "array"],
    "Control!B4": ["0", "literal"],
}
CACHED = [55, "Cached formula result may be stale"]
LITERAL = [85, "Stored cell value without display formatting"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data, sort_keys=True, allow_nan=False).encode()


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate JSON key")
    return dict(pairs)


def write_word(path):
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    doc = Document()
    table = doc.add_table(rows=1, cols=5)
    for cell, title in zip(table.rows[0].cells, COLUMNS, strict=True):
        cell.text = title
    for i in range(1, 13):
        label, scale, compound, tolerance, control = [c.paragraphs[0] for c in table.add_row().cells]
        label.add_run(f"Batch-{i}")
        scale.add_run("10")
        scale.add_run(f"{-i if i % 2 else i:+d}").font.superscript = True
        scale.add_run(" m")
        scale.add_run("2").font.superscript = True
        compound.add_run("C")
        if i > 1:
            compound.add_run(str(i)).font.subscript = True
        compound.add_run("H")
        compound.add_run(str(2 * i + 2)).font.subscript = True
        tolerance.add_run(str(100 + i))
        symbol = OxmlElement("w:sym")
        symbol.set(qn("w:font"), "Symbol")
        symbol.set(qn("w:char"), "F0B1")
        tolerance.add_run()._r.append(symbol)
        tolerance.add_run(f"{i}mm")
        control.add_run(str(200 + i))
    doc.save(path)


def write_book(path):
    from xlsxwriter import Workbook

    with Workbook(path, {"in_memory": True}) as book:
        orders = book.add_worksheet("Orders")
        orders.write_row("A1", [7, 8, 9])
        orders.write_row("A2", [4, 5, 6])
        orders.write_array_formula("A4:C5", "{=A1:C2*2}")
        orders.write_number("D4", 0)
        orders.write_formula("D5", "=3+4", None, 7)
        orders.write_array_formula("A7:C7", "{=A1:C1*2}", None, 14)
        orders.write_number("B7", 16)
        orders.write_number("C7", 18)
        book.add_worksheet("Control").write_number("B4", 0)


def reference(path):
    from openpyxl import load_workbook
    from openpyxl.worksheet.cell_range import CellRange

    formulas = load_workbook(path)
    values = load_workbook(path, data_only=True)
    ranges = {sheet.title: sheet.array_formulae for sheet in formulas}
    cells = {}
    for sheet in formulas:
        areas = [CellRange(ref) for ref in ranges[sheet.title].values()]
        for row in sheet:
            for cell in row:
                if cell.value is None:
                    continue
                ref = cell.coordinate
                kind = "formula" if cell.data_type == "f" else "literal"
                if any(ref in area for area in areas):
                    kind = "array"
                cells[f"{sheet.title}!{ref}"] = [str(values[sheet.title][ref].value), kind]
    return {"ranges": ranges, "cells": cells}


def word_rows(blocks):
    grid = {}
    for block in blocks:
        key = block["row"], block["column"]
        require(type(key[0]) is int and 1 <= key[0] <= len(WORD), "bad DOCX row number")
        require(type(key[1]) is int and 1 <= key[1] <= len(COLUMNS), "bad DOCX column number")
        require(block["table"] == 1 and key not in grid, "unexpected table or duplicate DOCX cell")
        grid[key] = block["text"]
    require(len(grid) == len(WORD) * len(COLUMNS), "wrong DOCX cell count")
    return [[grid[row, col] for col in range(1, len(COLUMNS) + 1)] for row in range(1, len(WORD) + 1)]


def sheet_cells(blocks):
    cells = {}
    for block in blocks:
        key = f"{block['sheet']}!{block['cell']}"
        require(key not in cells, f"duplicate XLSX cell {key}")
        cells[key] = [block["text"], block["confidence"], block["reason"]]
    return cells


def pandoc_rows(plain):
    # The plain writer separates these columns with padding. Keep the space within the scale.
    return [re.split(r" {2,}", line.strip()) for line in plain.splitlines() if line.strip(" -")]


def score_word(rows):
    require(len(rows) == len(WORD) and rows[0] == COLUMNS, "wrong DOCX header or row count")
    counts = dict.fromkeys(COLUMNS[1:], 0)
    for row, target in zip(rows[1:], WORD[1:], strict=True):
        require(type(row) is list and len(row) == 5 and all(type(v) is str for v in row), "bad DOCX row")
        require(row[0] == target[0], "wrong DOCX sample or row order")
        for i, title in enumerate(COLUMNS[1:], 1):
            counts[title] += "".join(row[i].split()) == "".join(target[i].split())
    return counts


def score_sheet(cells):
    require(cells.keys() == SHEET.keys(), "wrong XLSX cells")
    counts = {"array": 0, "formula": 0, "literal": 0}
    for address, (expected, kind) in SHEET.items():
        observed = cells[address]
        require(type(observed) is list and len(observed) == 3, "bad XLSX observation")
        text, confidence, reason = observed
        require(type(text) is str and type(confidence) is int and type(reason) is str, "bad XLSX fields")
        counts[kind] += observed == [expected, *(LITERAL if kind == "literal" else CACHED)]
    return counts


# Bind the report to the actual document and sheet parts, excluding ZIP timestamps.
PARTS = {
    "word/document.xml": "6e678609f69f65b8e32493fd652f4694cb71f9c9e1011ad943fd66bc3f63e47a",
    "xl/workbook.xml": "60bd0d3bb71ba13a9452c6e2e6f53efd812005fd01a9fb377b7d5699391953d0",
    "xl/worksheets/sheet1.xml": "c4c185cd69002746dcdc2a5dd241fe0d553989ceadedb0a36a2dcc08ad76afd7",
    "xl/worksheets/sheet2.xml": "945b4935313de3cab5878d3df758b0087ab1192ce7072e2241c04eac1a423a0f",
}
BASELINE = "a7fcc8416b7db652809a6fd0725bdd1250f683410d1a86653c6fe0edde1a83d3"
SPIDER_PACKAGES = {
    "cssselect2": "0.10.1",
    "lxml": "6.2.1",
    "pypdf": "7.4.2",
    "tinycss2": "1.5.1",
    "webencodings": "0.6.1",
}


def identity(root):
    source = root / "spider_extract"
    require((source / "office.py").is_file(), "expected Spider source checkout")
    files = {p.name: digest(p.read_bytes()) for p in source.glob("*.py")}
    (label,) = re.findall(r'^\s*version: "([^"]+)"', (root / "package.blood").read_text(), re.MULTILINE)
    return {"version": label, "source_sha256": digest(canonical(files))}


def report(builds, word, sheet, oracle):
    require(builds.keys() == set(SPIDERS), "wrong Spider readers")
    for build in builds.values():
        require(build.keys() == {"version", "source_sha256"}, "invalid Spider identity")
        require(re.fullmatch(r"\d+\.\d+\.\d+", build["version"]), "invalid Spider version")
        require(re.fullmatch("[a-f0-9]{64}", build["source_sha256"]), "invalid Spider source hash")
    require(builds["before"]["source_sha256"] == BASELINE, "wrong Spider baseline")
    require(word.keys() == {*SPIDERS, "python-docx", "pandoc"}, "wrong DOCX readers")
    require(sheet.keys() == set(SPIDERS), "wrong XLSX readers")
    require(oracle == {"ranges": RANGES, "cells": SHEET}, "wrong openpyxl reference")
    scores = {
        "docx": {name: score_word(rows) for name, rows in word.items()},
        "xlsx": {name: score_sheet(cells) for name, cells in sheet.items()},
    }
    body = {
        "runner_sha256": digest(Path(__file__).read_bytes()),
        "parts_sha256": PARTS,
        "builds": builds,
        "spider_packages": SPIDER_PACKAGES,
        "packages": PACKAGES,
        "pandoc": PANDOC,
        "expected_docx": WORD,
        "openpyxl": oracle,
        "docx": word,
        "xlsx": sheet,
        "scores": scores,
    }
    return {**body, "report_sha256": digest(canonical(body))}


def verify(path):
    saved = json.loads(path.read_bytes(), object_pairs_hook=unique)
    expected = report(saved["builds"], saved["docx"], saved["xlsx"], saved["openpyxl"])
    require(canonical(saved) == canonical(expected), "report changed")
    return saved


def read(python, root, path):
    data = subprocess.check_output([python, "-B", "-m", "spider_extract", "read", path], cwd=root, timeout=20)
    result = json.loads(data, object_pairs_hook=unique)
    require(result["format"] == path.suffix[1:] and result["issues"] == [], "unexpected Spider result")
    return result["blocks"]


def measure(python, roots):
    require({p: version(p) for p in PACKAGES} == PACKAGES, f"expected {PACKAGES}")
    from docx import Document

    check = (
        "from importlib.metadata import version; import sys,json; "
        "print(json.dumps({p:version(p) for p in sys.argv[1:]}))"
    )
    installed = subprocess.check_output([python, "-IBc", check, *SPIDER_PACKAGES], timeout=10)
    require(json.loads(installed) == SPIDER_PACKAGES, f"expected Spider packages {SPIDER_PACKAGES}")
    pandoc = subprocess.check_output(["pandoc", "--version"], timeout=10).decode().splitlines()[0]
    require(pandoc == PANDOC, f"expected {PANDOC}")
    builds = {name: identity(root) for name, root in roots.items()}
    with TemporaryDirectory() as work:
        doc = Path(work).resolve() / "values.docx"
        book = doc.with_suffix(".xlsx")
        write_word(doc)
        write_book(book)
        with ZipFile(doc) as a, ZipFile(book) as b:
            for part, expected in PARTS.items():
                archive = a if part.startswith("word/") else b
                require(digest(archive.read(part)) == expected, f"fixture changed in {part}")
        oracle = reference(book)
        word = {name: word_rows(read(python, root, doc)) for name, root in roots.items()}
        sheet = {name: sheet_cells(read(python, root, book)) for name, root in roots.items()}
        (table,) = Document(doc).tables
        word["python-docx"] = [[cell.text for cell in r.cells] for r in table.rows]
        plain = subprocess.check_output(["pandoc", doc, "-t", "plain", "--wrap=none"], timeout=20)
        word["pandoc"] = pandoc_rows(plain.decode())
    require(builds == {name: identity(root) for name, root in roots.items()}, "Spider changed during run")
    return report(builds, word, sheet, oracle)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--verify", type=Path, metavar="REPORT")
    action.add_argument("--run", type=Path, metavar="NEW_REPORT")
    cli.add_argument("--before", type=Path, help="trusted baseline checkout")
    cli.add_argument("--after", type=Path, help="trusted candidate checkout")
    cli.add_argument("--spider-python", type=Path, help="path to Python with Spider dependencies")
    args = cli.parse_args()
    if args.verify:
        result = verify(args.verify)
    else:
        if not (args.before and args.after and args.spider_python):
            cli.error("--run requires --before, --after and --spider-python")
        if args.run.exists():
            cli.error("choose an unused report path")
        # Resolving symlinks here would bypass the reader's virtual environment.
        result = measure(args.spider_python.absolute(), {"before": args.before, "after": args.after})
        with args.run.open("x", encoding="utf-8") as out:
            json.dump(result, out, indent=2, ensure_ascii=False)
            out.write("\n")
    print(json.dumps(result["scores"], indent=2))


if __name__ == "__main__":
    main()
