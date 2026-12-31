#!/usr/bin/env python3
"""Exercise the optional CLI against saved inputs and generated binary fixtures."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
DOCS = EXAMPLES / "documents"
CATALOG = DOCS / "catalog.html"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
X = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def run(mode, file, *flags, status=0):
    args = [sys.executable, "-m", "spider_extract", mode, file, *flags]
    if mode in ("structured", "suggest"):
        args.extend(["--spider", str(Path(sys.argv[1]).resolve())])
    proc = subprocess.run(args, cwd=ROOT, capture_output=True, check=False, timeout=20)
    assert proc.returncode == status, (args, proc.returncode, proc.stderr[:500], proc.stdout[:500])
    if status == 2:
        assert not proc.stdout and proc.stderr and b"Traceback" not in proc.stderr, proc
        return None
    return json.loads(proc.stdout)


def queries(tmp):
    feed = DOCS / "feed.xml"
    assert run("query", feed, "--xml", "--xpath", "sum(//default:item/@boxes)") == 7
    assert run("query", feed, "--xml", "--css", "default|item:nth-of-type(2)", "--attr", "sku") == ["PT-02"]
    assert run("query", CATALOG, "--xpath", "//h2/ancestor::article[1]/@data-sku | //title/text()") == [
        "Pier stationery",
        "PT-01",
        "PT-02",
    ]
    assert run("query", CATALOG, "--xpath", "false()") is False
    assert run("query", CATALOG, "--xpath", "string(//h2)") == "Linen paper"
    assert run("query", CATALOG, "--xpath", "1 div 0") == "inf"
    assert run("query", CATALOG, "--css", "article:has(> span[content]) a[href^='/']", "--attr", "href") == [
        "/paper",
        "/pen",
    ]
    assert run("query", CATALOG, "--css", "article:nth-child(2 of .card) > :is(h1,h2)") == ["Blue pen"]
    assert run("query", CATALOG, "--css", "[data-sku='pt-02' i] :where(h2)") == ["Blue pen"]
    assert run("query", CATALOG, "--css", "aside", status=1) == []
    for flags in [
        ("--xpath", "//*["),
        ("--css", "div::before"),
        ("--css", "a" * 8193),
        ("--xpath", "//h2", "--attr", "href"),
        ("--xpath", "//*", "--css", "div"),
    ]:
        run("query", CATALOG, *flags, status=2)
    invalid = tmp / "input.xml"
    for data in [
        b"<x>",
        b'<!DOCTYPE x [<!ENTITY t SYSTEM "file:///etc/hosts">]><x>&t;</x>',
        b'<!DOCTYPE x [<!ENTITY a "a"><!ENTITY b "&a;&a;">]><x>&b;</x>',
        b"\xff",
        b"x" * 2097153,
        b"<x>" + b"<a/>" * 10001 + b"</x>",
    ]:
        invalid.write_bytes(data)
        run("query", invalid, "--xml", "--xpath", "//*", status=2)
    run("read", "https://example.org/page.html", status=2)
    run("read", tmp, status=2)


def html(tmp):
    report = run("read", CATALOG)
    assert "Blue pen" in report["text"] and "Organization" not in report["text"]
    article = run("article", DOCS / "harbor.html")
    assert article["metadata"] == {"title": "夜の便を増発", "language": "ja", "author": "中村 花"}
    assert article["text"] == "来月から、西埠頭を出発する夜の便が増えます。\n\n乗船券は月曜日から販売します。"
    assert article["evidence"]["language"]["location"] == "/html/@lang"
    assert article["blocks"][0]["confidence"] >= 75 and article["blocks"][1]["reason"]
    assert run("article", EXAMPLES / "article.html")["metadata"]["author"] == "Ada Lane"
    page = tmp / "page.html"
    page.write_text("<p>Read me</p>" + "<div>" * 500 + "<p>Truncated</p>")
    run("read", page, status=2)
    run("query", page, "--css", "p", status=2)
    for lang, text in [
        ("zh", "最新的渡轮时刻表已经公布。"),
        ("ar", "متى تنطلق العبّارة التالية من الميناء؟"),
        ("hi", "आज से बंदरगाह के लिए नई नौका सेवा शुरू हुई।"),
        ("th", "บริการเรือเที่ยวใหม่เริ่มวันนี้"),
    ]:
        page.write_text(
            f'<article lang="{lang}"><p>{text}</p><p hidden>{text}</p></article>', encoding="utf-8"
        )
        result = run("article", page)
        assert result["metadata"]["language"] == lang and result["text"] == text
    page.write_text(
        """
    <div class="entry-content tag-social with-sidebar">
      <p>Auf dem Platz sammeln sich die Gäste und warten auf den Beginn der Veranstaltung.</p>
      <h2>Der Ablauf</h2><p>Die Türen öffnen sich am frühen Nachmittag und bleiben bis zum Abend geöffnet.</p>
      <h3>Weitere Nachrichten</h3>
      <div class="newsletter"><p>Hier erfahren Sie mehr über unser Angebot.</p></div>
    </div>""",
        encoding="utf-8",
    )
    result = run("article", page)
    assert [b["text"] for b in result["blocks"]] == [
        "Auf dem Platz sammeln sich die Gäste und warten auf den Beginn der Veranstaltung.",
        "Der Ablauf",
        "Die Türen öffnen sich am frühen Nachmittag und bleiben bis zum Abend geöffnet.",
    ]
    page.write_text(
        "<article><p>新しい<ruby>航路<rt>こうろ</rt></ruby>が今日から始まります。</p></article>",
        encoding="utf-8",
    )
    assert run("article", page)["text"] == "新しい航路が今日から始まります。"
    page.write_text("<article><h2>Headings alone should not qualify.</h2></article>")
    assert run("article", page, status=1)["text"] == ""
    page.write_text("<article><p>Two similarly sized stories appear here.</p></article>" * 2)
    assert run("article", page, status=1)["issues"]
    page.write_text("<article><a href='/'>This page has only one link.</a></article>")
    assert run("article", page, status=1)["text"] == ""


def structured(tmp):
    item = run("structured", DOCS / "shipments.csv")["items"][0]
    assert item["value"]["region"] == "North, west"
    assert item["evidence"]["region"]["location"] == "row[2]/column[2]"
    path = tmp / "items.json"
    path.write_text('[{"a/b~": [42]}]')
    assert run("structured", path)["items"][0]["evidence"]["a/b~"]["location"] == "/0/a~1b~0"
    lines = tmp / "items.jsonl"
    lines.write_text('{"sku":"A"}\n\n{"sku":"B"}')
    assert run("structured", lines)["items"][1]["location"] == "line[3]"
    for name, data in [
        ("a.json", '{"n":1,"n":2}'),
        ("a.json", "[1]"),
        ("a.json", '{"n":NaN}'),
        ("a.json", '{"n":9007199254740993.0}'),
        ("a.jsonl", '{"n":1e-1000}'),
        ("a.jsonl", "{}\n{"),
        ("a.csv", "sku,sku\na,b"),
        ("a.csv", "a,b\n1"),
    ]:
        file = tmp / name
        file.write_text(data)
        run("structured", file, status=2)
    report = run("structured", CATALOG)
    assert report["jsonld"]["items"][0]["value"]["name"] == "Pier stationery"
    first = report["items"][0]
    assert first["price"] == "4.50"
    sources = {e["field"]: e for e in first["evidence"]}
    assert sources["price"]["confidence"] > sources["name"]["confidence"]
    assert sources["price"]["location"] and sources["price"]["reason"]
    page = tmp / "input.html"
    page.write_text('<script type="application/ld+json" src="https://example.invalid/"></script>')
    assert run("structured", page, status=1)["issues"][0]["reason"] == "external"
    page.write_text(
        '<ul><li><h2><a href="/a">First</a></h2></li><li><h2><a href="/b">Second</a></h2></li></ul>'
    )
    assert [i["url"] for i in run("structured", page)["items"]] == ["/a", "/b"]
    schema = run("suggest", CATALOG)
    assert schema["key"] == "sku" and schema["rows"] == "main > article"
    assert {field["name"] for field in schema["fields"]} == {"name", "price", "currency", "sku", "url"}
    file = tmp / "schema.json"
    file.write_text(json.dumps(schema))
    rows = subprocess.check_output([sys.argv[1], "extract", CATALOG, "--schema", file], timeout=5)
    assert [i["data"]["price"] for i in json.loads(rows)] == ["4.50", "2.25"]
    baseline = tmp / "catalog-baseline.json"
    subprocess.run(
        [sys.argv[1], "record", CATALOG, "--schema", file, "--output", baseline], check=True, timeout=5
    )
    result = subprocess.check_output([sys.argv[1], "test", baseline, "--against", CATALOG], timeout=5)
    assert json.loads(result) == {"ok": True, "changes": []}
    assert run("suggest", EXAMPLES / "discover-table.html")["key"] == "sku"
    assert run("suggest", EXAMPLES / "jsonld.html", status=1) is None
    page.write_text(CATALOG.read_text().replace("</main>", "<article>Unknown</article></main>"))
    assert run("suggest", page, status=1) is None


def pdf(tmp):
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 10 Tf 10 10 Td (Delivery) Tj ET")
    page.replace_contents(content)
    writer.add_metadata({"/Title": "Dispatch"})
    file = tmp / "dispatch.pdf"
    writer.write(file)
    result = run("read", file)
    assert result["text"] == "Delivery" and result["metadata"]["title"] == "Dispatch"
    assert result["blocks"][0]["location"] == "page[1]"
    writer.add_blank_page(width=200, height=200)
    writer.write(file)
    assert run("read", file, status=1)["issues"] == ["page 2 has no extractable text"]
    writer.encrypt("demo")
    writer.write(file)
    run("read", file, status=2)
    file.write_bytes(b"%PDF-1.4\ntruncated")
    run("read", file, status=2)


def relations(*pairs):
    body = "".join(
        f'<Relationship Id="r{i}" Type="{REL}/{kind}" Target="{path}"/>'
        for i, (kind, path) in enumerate(pairs, 1)
    )
    return (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + body
        + "</Relationships>"
    )


def archive(file, main, parts):
    with ZipFile(file, "w", compression=ZIP_DEFLATED) as out:
        out.writestr("_rels/.rels", relations(("officeDocument", main)))
        out.writestr(
            "docProps/core.xml",
            '<coreProperties xmlns="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>Ada</dc:creator></coreProperties>',
        )
        for key, value in parts.items():
            out.writestr(key, value)


def office(tmp):
    doc = tmp / "word.docx"
    main = "word/document.xml"
    body = f'<document xmlns="{W}"><body><p><r><t>Field </t><t>Notes</t></r></p></body></document>'
    archive(doc, main, {main: body})
    report = run("read", doc)
    assert report["metadata"]["author"] == "Ada" and report["text"] == "Field Notes"
    assert report["blocks"][0]["location"] == main + "#w:p[1]"
    text_box = "<txbxContent><p><r><t>Caption</t></r></p></txbxContent>"
    archive(doc, main, {main: body.replace("</r>", text_box + "</r>")})
    assert run("read", doc)["text"] == "Field Notes\n\nCaption"
    # Word can store punctuation and spacing as run elements. Dropping them
    # silently merges the lot ID with the quantity in the same table cell.
    manifest = f"""<w:document xmlns:w="{W}"><w:body><w:tbl>
      <w:tr><w:tc><w:p><w:r><w:t>Lot AC</w:t><w:noBreakHyphen/><w:t>12</w:t>
        <w:ptab w:alignment="right" w:relativeTo="margin" w:leader="dot"/>
        <w:t>19 cartons</w:t></w:r></w:p></w:tc></w:tr>
      <w:tr><w:tc><w:p><w:r><w:t>Lot AC</w:t></w:r><w:r><w:noBreakHyphen/></w:r>
        <w:r><w:t>13</w:t><w:tab/><w:t>8 cartons</w:t><w:br/><w:t>Fragile</w:t></w:r>
        </w:p></w:tc></w:tr>
    </w:tbl></w:body></w:document>"""
    archive(doc, main, {main: manifest})
    result = run("read", doc)
    assert [(b["location"], b["text"]) for b in result["blocks"]] == [
        (main + "#w:p[1]", "Lot AC-12\t19 cartons"),
        (main + "#w:p[2]", "Lot AC-13\t8 cartons\nFragile"),
    ]
    for parts in [
        {main: "<!DOCTYPE document>" + body},
        {main: body, "../escape": "unsafe"},
        {main: body, main.upper(): body},
        {main: body, "blob": b"z" * 1048576},
        {main: body, "_rels/r.xml": "invalid", "abc": "x" * 8388609},
        {main: "<document/>"},
    ]:
        archive(doc, main, parts)
        run("read", doc, status=2)
    archive(doc, "https://example.invalid/", {})
    run("read", doc, status=2)
    slides = tmp / "deck.pptx"
    main = "ppt/presentation.xml"
    parts = {
        main: f'<presentation xmlns="{P}" xmlns:r="{REL}"><sldIdLst><sldId r:id="r2"/><sldId r:id="r1"/></sldIdLst></presentation>',
        "ppt/_rels/presentation.xml.rels": relations(("slide", "slides/a.xml"), ("slide", "slides/b.xml")),
    }
    for name in ("a", "b"):
        parts[f"ppt/slides/{name}.xml"] = (
            f'<sld xmlns="{P}" xmlns:a="{A}"><a:p><a:r><a:t>{name}</a:t></a:r></a:p></sld>'
        )
    archive(slides, main, parts)
    blocks = run("read", slides)["blocks"]
    assert [(b["slide"], b["text"]) for b in blocks] == [(1, "b"), (2, "a")]
    book = tmp / "data.xlsx"
    main = "xl/workbook.xml"
    parts = {
        main: f'<workbook xmlns="{X}" xmlns:r="{REL}"><sheets><sheet name="Stock" r:id="r1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": relations(
            ("worksheet", "/xl/sheet.xml"), ("sharedStrings", "strings.xml")
        ),
        "xl/strings.xml": f'<sst xmlns="{X}"><si><r><t>Bl</t></r><r><t>ue</t></r></si></sst>',
        "xl/sheet.xml": f'<worksheet xmlns="{X}"><sheetData><row><c r="A1" t="s"><v>0</v></c><c r="C1" t="inlineStr"><is><t>Pen</t></is></c><c r="D1"><f>1+1</f><v>2</v></c><c r="E1"><f>1+2</f></c></row></sheetData></worksheet>',
    }
    archive(book, main, parts)
    result = run("read", book, status=1)
    assert [(b["cell"], b["text"]) for b in result["blocks"]] == [("A1", "Blue"), ("C1", "Pen"), ("D1", "2")]
    assert result["blocks"][0]["sheet"] == "Stock" and result["issues"]
    assert result["blocks"][0]["confidence"] > result["blocks"][2]["confidence"]
    sheet = parts["xl/sheet.xml"]
    parts["xl/sheet.xml"] = sheet.replace("<t>Pen</t>", '<t xml:space="preserve"> Pen </t>')
    archive(book, main, parts)
    assert run("read", book, status=1)["blocks"][1]["text"] == " Pen "
    parts["xl/sheet.xml"] = sheet.replace('r="C1"', 'r="A1"')
    archive(book, main, parts)
    run("read", book, status=2)
    parts["xl/sheet.xml"] = sheet.replace("<v>0", "<v>-1")
    archive(book, main, parts)
    run("read", book, status=2)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        for check in (queries, html, structured, pdf, office):
            check(Path(directory))
    print("Document readers, selectors, evidence and native schema checks passed")
