#!/usr/bin/env python3
"""Exercise the optional CLI against saved inputs and generated binary fixtures."""

import json
import os
import resource
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    TextStringObject,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
DOCS = EXAMPLES / "documents"
CATALOG = DOCS / "catalog.html"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
X = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def run(mode, file, *flags, status=0, env=None, setup=None):
    args = [sys.executable, "-m", "spider_extract", mode, file, *flags]
    if mode in ("structured", "suggest"):
        args.extend(["--spider", str(Path(sys.argv[1]).resolve())])
    proc = subprocess.run(
        args, cwd=ROOT, capture_output=True, check=False, timeout=20, env=env, preexec_fn=setup
    )
    assert proc.returncode == status, (args, proc.returncode, proc.stderr[:500], proc.stdout[:500])
    if status == 2:
        assert not proc.stdout and proc.stderr and b"Traceback" not in proc.stderr, proc
        return None
    return json.loads(proc.stdout)


def queries(tmp):
    feed = DOCS / "feed.xml"
    assert run("query", feed, "--xml", "--xpath", "sum(//default:item/@boxes)") == 7
    assert run("query", feed, "--xml", "--css", "default|item:nth-of-type(2)", "--attr", "sku") == ["PT-02"]
    parts = tmp / "parts.xml"
    parts.write_text('<parts xmlns:p="urn:parts"><item p:sku="A" sku="B" xml:lang="de"/></parts>')
    for attr, expected in [("p:sku", "A"), ("{urn:parts}sku", "A"), ("xml:lang", "de"), ("sku", "B")]:
        assert run("query", parts, "--xml", "--css", "item[p|sku]", "--attr", attr) == [expected]
    run("query", parts, "--xml", "--css", "item", "--attr", "unknown:sku", status=2)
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
    pdf_ocr(tmp, file, result)
    widget = DictionaryObject(
        {
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Tx"),
            NameObject("/V"): TextStringObject("private-field-value"),
        }
    )
    page.annotations = ArrayObject([widget])
    writer.write(file)
    result = run("read", file, status=1)
    assert result["text"] == "Delivery" and "private-field-value" not in json.dumps(result)
    assert len(result["issues"]) == 1 and "page 1 has form widgets" in result["issues"][0]
    page.annotations = None
    writer.add_blank_page(width=200, height=200)
    writer.write(file)
    assert run("read", file, status=1)["issues"] == ["page 2 has no extractable text"]
    writer.encrypt("demo")
    writer.write(file)
    run("read", file, status=2)
    file.write_bytes(b"%PDF-1.4\ntruncated")
    run("read", file, status=2)


def image_page(writer):
    # Draw TOTAL 420 directly into a monochrome raster. No font or text
    # operators can supply the answer to either of the PDF readers.
    glyphs = {
        "T": (31, 4, 4, 4, 4, 4, 4),
        "O": (14, 17, 17, 17, 17, 17, 14),
        "A": (14, 17, 17, 31, 17, 17, 17),
        "L": (16, 16, 16, 16, 16, 16, 31),
        " ": (0,) * 7,
        "4": (2, 6, 10, 18, 31, 2, 2),
        "2": (14, 17, 1, 2, 4, 8, 31),
        "0": (14, 17, 17, 17, 17, 17, 14),
    }
    width, height = 112, 23
    pixels = bytearray(b"\xff" * width * height)
    for i, char in enumerate("TOTAL 420"):
        for y, bits in enumerate(glyphs[char]):
            for x in range(5):
                if bits & (1 << (4 - x)):
                    pixels[(8 + y) * width + 8 + i * 8 + x] = 0
    page = writer.add_blank_page(width=560, height=115)
    image = DecodedStreamObject()
    image.set_data(bytes(pixels))
    image.update({
        NameObject("/Type"): NameObject("/XObject"),
        NameObject("/Subtype"): NameObject("/Image"),
        NameObject("/Width"): NumberObject(width),
        NameObject("/Height"): NumberObject(height),
        NameObject("/ColorSpace"): NameObject("/DeviceGray"),
        NameObject("/BitsPerComponent"): NumberObject(8),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/XObject"): DictionaryObject({NameObject("/Im"): writer._add_object(image)})
    })
    stream = DecodedStreamObject()
    stream.set_data(b"q 560 0 0 115 0 0 cm /Im Do Q")
    page.replace_contents(stream)


def pdf_ocr(tmp, native, expected):
    tools = tmp / "local OCR tools"
    tools.mkdir()
    scratch = tmp / "OCR scratch"
    scratch.mkdir()
    env = dict(os.environ, PATH=str(tools), TMPDIR=str(scratch))
    assert run("read", native, "--ocr", env=env) == expected
    run("read", CATALOG, "--ocr", status=2)
    file = tmp / "scanned dispatch.pdf"
    writer = PdfWriter(clone_from=native)
    image_page(writer)
    writer.add_page(writer.pages[0])
    writer.write(file)
    ordinary = run("read", file, status=1)
    assert ordinary["text"] == "Delivery\n\nDelivery"
    assert ordinary["issues"] == ["page 2 has no extractable text"]
    missing = run("read", file, "--ocr", env=env, status=1)
    assert missing["blocks"] == ordinary["blocks"] and "requires pdftoppm" in missing["issues"][0]

    def check(report):
        blocks = report["blocks"]
        assert [blocks[0], blocks[2]] == ordinary["blocks"]
        assert report["metadata"] == expected["metadata"]
        assert blocks[1]["via"] == "PDF OCR" and blocks[1]["location"] == "page[2]"
        assert blocks[1]["confidence"] < blocks[0]["confidence"] and "Tesseract" in blocks[1]["reason"]
        assert "420" in blocks[1]["text"] and report["text"] == "\n\n".join(b["text"] for b in blocks)
        assert report["issues"] == ["page 2 OCR returned text that needs review"]

    if "--test-ocr" in sys.argv[2:]:
        check(run("read", file, "--ocr", status=1))
        assert run("read", native, "--ocr") == expected
        blank = tmp / "blank.pdf"
        empty = PdfWriter()
        empty.add_blank_page(width=200, height=100)
        empty.write(blank)
        result = run("read", blank, "--ocr", status=1)
        assert result["blocks"] == [] and result["issues"] == ["page 1 OCR returned no text"]
        print("Local Poppler and Tesseract OCR passed")

    (tools / "python3").symlink_to(sys.executable)
    program = r"""#!/usr/bin/env python3
import os, sys, time
mode = os.environ["MODE"]
data = sys.stdin.buffer.read()
assert os.environ["OMP_THREAD_LIMIT"] == "1"
if sys.argv[0].endswith("pdftoppm"):
    assert data.startswith(b"%PDF") and sys.argv[-1] == "-"
    assert "-hide-annotations" in sys.argv and "-cropbox" in sys.argv
    assert sys.argv[sys.argv.index("-scale-to") + 1] == "2048"
    assert sys.argv[2] == sys.argv[4]
    if mode not in ("many", "timeout"):
        assert sys.argv[2] == "2"
    if mode == "render":
        sys.exit("private renderer diagnostic")
    if mode == "dimensions":
        sys.stdout.buffer.write(b"P5\n2049 1\n255\n" + b"x" * 2049)
    else:
        sys.stdout.buffer.write(b"P5\n1 1\n255\nX")
else:
    assert sys.argv[1:] == ["stdin", "stdout", "-l", "eng"] and data == b"P5\n1 1\n255\nX"
    if mode == "timeout":
        time.sleep(30)
    if mode == "fail":
        print("private partial output")
        sys.exit("private OCR diagnostic")
    if mode == "short_write":
        os.write(1, b"private" * 32)
    elif mode == "exact":
        sys.stdout.buffer.write(b"X" * 65536)
    elif mode == "large":
        print("X" * 70000)
    else:
        print("   " if mode == "blank" else "TOTAL 420")
"""
    for tool in ("pdftoppm", "tesseract"):
        path = tools / tool
        path.write_text(program)
        path.chmod(0o700)

    def lower_limit():
        resource.setrlimit(resource.RLIMIT_FSIZE, (128, 128))

    def mock(mode):
        setup = lower_limit if mode == "short_write" else None
        report = run("read", file, "--ocr", status=1, env=dict(env, MODE=mode), setup=setup)
        assert not list(scratch.iterdir())
        return report

    check(mock("success"))
    assert mock("exact")["blocks"][1]["text"] == "X" * 65536
    for mode, message in [
        ("blank", "returned no text"),
        ("render", "failed running pdftoppm"),
        ("dimensions", "invalid image dimensions"),
        ("fail", "failed running tesseract"),
        ("large", "tesseract output limit"),
        ("short_write", "tesseract output limit"),
    ]:
        report = mock(mode)
        assert report["blocks"] == ordinary["blocks"]
        assert message in report["issues"][0] and "private" not in json.dumps(report), report
    for _ in range(8):
        writer.add_blank_page(width=50, height=50)
    writer.write(file)
    report = mock("many")
    assert len(report["blocks"]) == 10 and report["issues"][-1] == "page 11 OCR skipped after the page limit"
    report = mock("timeout")
    assert report["blocks"] == ordinary["blocks"]
    assert "timed out running tesseract" in report["issues"][0]
    assert any("skipped after the time limit" in issue for issue in report["issues"])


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


def word_revisions(doc, main):
    # Moving a run should leave only its destination. Deleted runs can
    # contain visible controls and even text boxes with their own paragraphs.
    body = f"""<w:document xmlns:w="{W}"><w:body>
        <w:p><w:r><w:t xml:space="preserve">Total </w:t></w:r>
          <w:del w:id="1" w:author="Ada"><w:r><w:delText>250</w:delText>
            <w:tab/><w:br/><w:noBreakHyphen/></w:r></w:del>
          <w:ins w:id="2" w:author="Ada"><w:r><w:t>40</w:t></w:r></w:ins>
          <w:r><w:t xml:space="preserve"> boxes</w:t></w:r></w:p>
        <w:p><w:r><w:t xml:space="preserve">Deliver </w:t></w:r>
          <w:moveFrom w:id="3" w:author="Ada"><w:r><w:t xml:space="preserve">on Monday </w:t>
            <w:footnoteReference w:id="7"/></w:r></w:moveFrom>
          <w:r><w:t xml:space="preserve">at noon </w:t></w:r>
          <w:moveTo w:id="4" w:author="Ada"><w:r><w:t>on Monday</w:t></w:r></w:moveTo></w:p>
        <w:p><w:del w:id="5" w:author="Ada"><w:r><w:pict xmlns:v="urn:schemas-microsoft-com:vml">
          <v:shape><v:textbox><w:txbxContent>
            <w:p><w:r><w:t>Old instructions</w:t><w:endnoteReference w:id="8"/></w:r></w:p>
          </w:txbxContent></v:textbox></v:shape>
        </w:pict></w:r></w:del></w:p>
        <w:p><w:r><w:t>Dock 1</w:t></w:r></w:p>
    </w:body></w:document>"""
    archive(doc, main, {main: body})
    result = run("read", doc)
    assert result["text"] == "Total 40 boxes\n\nDeliver at noon on Monday\n\nDock 1"
    assert [b["location"] for b in result["blocks"]] == [main + f"#w:p[{i}]" for i in (1, 2, 5)]


def word_notes(doc, main):
    # Footnotes and endnotes can use the same ID in different parts. Prefer
    # the relationship targets over guessed filenames or arbitrary ZIP parts.
    rels = "word/_rels/document.xml.rels"
    foot = "word/terms.xml"
    end = "word/sources.xml"
    body = f"""<w:document xmlns:w="{W}"><w:body>
        <w:p><w:r><w:t>All departures.</w:t><w:footnoteReference w:id="20"/></w:r>
          <w:del><w:r><w:footnoteReference w:id="3"/></w:r></w:del>
          <w:moveFrom><w:r><w:footnoteReference w:id="4"/></w:r></w:moveFrom>
        </w:p>
        <w:p><w:r><w:t>Pier 4.</w:t><w:endnoteReference w:id="20"/>
          <w:footnoteReference w:id="20"/></w:r></w:p>
    </w:body></w:document>"""
    terms = f"""<w:footnotes xmlns:w="{W}">
        <w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:t>Rule</w:t></w:r></w:p></w:footnote>
        <w:footnote w:id="3"><w:p><w:r><w:t>Deleted</w:t></w:r></w:p></w:footnote>
        <w:footnote w:id="4"><w:p><w:r><w:t>Old</w:t></w:r></w:p></w:footnote>
        <w:footnote w:id="5"><w:p><w:r><w:t>Unused</w:t></w:r></w:p></w:footnote>
        <w:footnote w:id="20">
          <w:p><w:r><w:footnoteRef/><w:tab/><w:t>Reserve weekends.</w:t></w:r></w:p>
          <w:tbl><w:tr><w:tc><w:p><w:r><w:t>土日</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
        </w:footnote>
    </w:footnotes>"""
    sources = f"""<w:endnotes xmlns:w="{W}"><w:endnote w:id="20" w:type="normal">
        <w:p><w:moveFrom w:id="6" w:author="Ada"><w:r><w:t>Old</w:t></w:r></w:moveFrom>
          <w:r><w:endnoteRef/><w:t>Schedule</w:t></w:r></w:p>
    </w:endnote></w:endnotes>"""
    links = relations(("endnotes", "sources.xml"), ("footnotes", "terms.xml"))
    parts = {main: body, rels: links, foot: terms, end: sources, "word/footnotes.xml": "unused"}
    archive(doc, main, parts)
    report = run("read", doc)
    assert report["text"].split("\n\n") == [
        "All departures.",
        "Pier 4.",
        "Reserve weekends.",
        "土日",
        "Schedule",
    ]
    notes = report["blocks"][2:]
    assert [(b["note"], b["note_id"], b["location"], b["reference"]) for b in notes] == [
        ("footnote", 20, foot + "#w:p[5]", main + "#w:p[1]"),
        ("footnote", 20, foot + "#w:p[6]", main + "#w:p[1]"),
        ("endnote", 20, end + "#w:p[1]", main + "#w:p[2]"),
    ]
    assert (notes[1]["table"], notes[1]["row"], notes[1]["column"]) == (1, 1, 1)
    for changed in [
        sources.replace("Schedule", ""),
        sources.replace('w:id="20"', 'w:id="8"'),
        sources.replace('w:type="normal"', 'w:type="separator"'),
    ]:
        archive(doc, main, {**parts, end: changed})
        report = run("read", doc, status=1)
        assert report["issues"] == ["endnote 20 has no extractable text"]
        assert report["text"].endswith("土日")
    excessive = "".join(f'<w:footnoteReference w:id="{i}"/>' for i in range(10001))
    for changed in [
        {main: body.replace('<w:footnoteReference w:id="20"/>', excessive, 1)},
        {foot: terms.replace('w:id="5"', 'w:id="020"')},
        {main: body.replace('w:id="20"', 'w:id="bad"')},
        {rels: relations(("footnotes", "terms.xml"))},
        {rels: relations(("footnotes", "terms.xml"), ("footnotes", "other.xml"))},
        {rels: links.replace("terms.xml", "../terms.xml")},
        {rels: links.replace('Target="terms.xml"', 'TargetMode="External" Target="terms.xml"')},
        {foot: "<!DOCTYPE footnotes>" + terms},
    ]:
        archive(doc, main, {**parts, **changed})
        run("read", doc, status=2)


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
    assert [(b["table"], b["row"], b["column"]) for b in result["blocks"]] == [(1, 1, 1), (1, 2, 1)]
    sparse = f"""<w:document xmlns:w="{W}"><w:body><w:tbl><w:tr>
        <w:trPr><w:gridBefore w:val="1"/></w:trPr>
        <w:tc><w:tcPr><w:gridSpan w:val="2"/></w:tcPr><w:p><w:r><w:t>East</w:t></w:r></w:p></w:tc>
        <w:tc><w:p/></w:tc>
        <w:tc><w:p><w:r><w:t>West</w:t></w:r></w:p>
          <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Nested</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
        </w:tc></w:tr></w:tbl></w:body></w:document>"""
    archive(doc, main, {main: sparse})
    assert [(b["table"], b["column"], b["text"]) for b in run("read", doc)["blocks"]] == [
        (1, 2, "East"),
        (1, 5, "West"),
        (2, 1, "Nested"),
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
    word_revisions(doc, main)
    word_notes(doc, main)
    word_tables(doc, main)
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
    assert run("read", slides, "--speaker-notes")["blocks"] == blocks
    run("read", slides, "--speaker", status=2)
    run("read", doc, "--speaker-notes", status=2)
    slide_tables(slides, main, parts)
    charts(slides, main, parts)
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
    empty_inline_strings(book, main, parts)
    merged_labels(book, main)
    array_formulas(book, main)
    chart_sheets(book, main)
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
    parts["xl/strings.xml"] = f'<sst xmlns="{X}"><si><t>List_x000D_West</t></si></sst>'
    sparse = f"""<worksheet xmlns="{X}"><sheetData><row r="3"><c/><c t="s"><v>0</v></c>
      <c r="Z3" t="inlineStr"><is><t>_x005F_x000D_</t></is></c><c><v>14</v></c></row>
      <row/><row><c t="str"><f>LABEL</f><v>_xD83D__xDE82_</v></c>
      <c t="inlineStr"><is><t>_x005F_x005F_x0012_</t></is></c></row></sheetData></worksheet>"""
    parts["xl/sheet.xml"] = sparse
    archive(book, main, parts)
    blocks = run("read", book)["blocks"]
    assert [(b["cell"], b["text"]) for b in blocks] == [
        ("B3", "List\rWest"),
        ("Z3", "_x000D_"),
        ("AA3", "14"),
        ("A5", "🚂"),
        ("B5", "_x005F_x0012_"),
    ]
    for bad in ('r="B3"', 'r="XFD3"', 'r="Z0"', 'r="Z1048577"'):
        parts["xl/sheet.xml"] = sparse.replace('r="Z3"', bad)
        archive(book, main, parts)
        run("read", book, status=2)


def word_tables(doc, main):
    # A shipping region spans two columns and three rows. Content controls
    # can wrap a row or cell without moving the following value to the left.
    before = '<w:trPr><w:gridBefore w:val="1"/></w:trPr>'
    span = '<w:gridSpan w:val="2"/>'
    rows = f"""
        <w:tr>{before}<w:tc><w:tcPr>{span}<w:vMerge w:val="restart"/></w:tcPr>
          <w:p><w:r><w:t>West</w:t></w:r></w:p><w:p><w:r><w:t>Portland</w:t></w:r></w:p></w:tc>
          <w:tc><w:p><w:r><w:t>12</w:t></w:r></w:p></w:tc></w:tr>
        <w:sdt><w:sdtContent><w:tr>{before}<w:sdt><w:sdtContent>
          <w:tc><w:tcPr>{span}<w:vMerge/></w:tcPr><w:p/></w:tc>
          </w:sdtContent></w:sdt><w:tc><w:p><w:r><w:t>18</w:t></w:r></w:p></w:tc>
        </w:tr></w:sdtContent></w:sdt>
        <w:tr>{before}<w:tc><w:tcPr>{span}<w:vMerge w:val="continue"/></w:tcPr><w:p/></w:tc>
          <w:customXml><w:tc><w:p><w:r><w:t>21</w:t></w:r></w:p></w:tc></w:customXml></w:tr>
        <w:tr>{before}<w:tc><w:tcPr>{span}</w:tcPr><w:p><w:r><w:t>East</w:t></w:r></w:p></w:tc>
          <w:tc><w:p><w:r><w:t>25</w:t></w:r></w:p></w:tc></w:tr>"""

    def read(data, status=0):
        body = f'<w:document xmlns:w="{W}"><w:body><w:tbl>{data}</w:tbl></w:body></w:document>'
        archive(doc, main, {main: body})
        return run("read", doc, status=status)

    result = read(rows)
    assert result["text"] == "West\n\nPortland\n\n12\n\n18\n\n21\n\nEast\n\n25"
    assert [
        (b["row"], b["column"], b.get("row_span"), b.get("column_span")) for b in result["blocks"]
    ] == [
        (1, 2, 3, 2), (1, 2, 3, 2), (1, 4, None, None), (2, 4, None, None),
        (3, 4, None, None), (4, 2, None, 2), (4, 4, None, None),
    ]
    # The deleted second row is still part of the three-row merge. Skip
    # all its paragraphs, including the ones in a nested table and text
    # stored in the merge continuation. Retain the inserted first row.
    deleted = before.replace("</w:trPr>", '<w:del w:id="1" w:author="Ada"/></w:trPr>')
    inserted = before.replace("</w:trPr>", '<w:ins w:id="2" w:author="Ada"/></w:trPr>')
    nested = """<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Item</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
        <w:p><w:r><w:t>Memo</w:t></w:r></w:p>"""
    edited = rows.replace(before, inserted, 1).replace(before, deleted, 1)
    edited = edited.replace("<w:p/>", "<w:p><w:r><w:t>Old</w:t></w:r></w:p>", 1)
    edited = edited.replace(
        "18</w:t></w:r></w:p>", '18</w:t><w:footnoteReference w:id="7"/></w:r></w:p>' + nested
    )
    edited = edited.replace("21</w:t></w:r></w:p>", "21</w:t></w:r></w:p>" + nested)
    revised = read(edited)
    assert revised["text"] == "West\n\nPortland\n\n12\n\n21\n\nItem\n\nMemo\n\nEast\n\n25"
    assert revised["blocks"][:3] == result["blocks"][:3]
    assert [(b["table"], b["row"], b["column"], b["location"]) for b in revised["blocks"][3:6]] == [
        (1, 3, 4, main + "#w:p[9]"), (3, 1, 1, main + "#w:p[10]"), (1, 3, 4, main + "#w:p[11]"),
    ]
    assert read(rows.replace(before, deleted, 1))["blocks"] == result["blocks"][3:]
    empty = read(f"<w:tr>{deleted}<w:tc>{nested}</w:tc></w:tr>", status=1)
    assert not empty["blocks"] and not empty["text"] and not empty["issues"]
    # Deleting a column marks individual cells without deleting the row.
    # Discard their notes and nested tables, but keep stored grid coordinates.
    cell_del = '<w:cellDel w:id="3" w:author="Ada"/>'
    cell = f"""<w:tc><w:tcPr>{span}{cell_del}</w:tcPr>
        <w:p><w:r><w:t>Obsolete</w:t><w:footnoteReference w:id="7"/></w:r></w:p>{nested}</w:tc>"""
    cells = read(f"""<w:tr><w:sdt><w:sdtContent>{cell}</w:sdtContent></w:sdt>
        <w:tc><w:tcPr><w:cellIns w:id="4" w:author="Ada"/></w:tcPr>
          <w:p><w:r><w:t>Current</w:t></w:r></w:p></w:tc>
        <w:tc><w:tcPr><w:tcPrChange w:id="5" w:author="Ada">
          <w:tcPr><w:cellDel w:id="6" w:author="Ada"/></w:tcPr>
          </w:tcPrChange></w:tcPr><w:p><w:r><w:t>Retained</w:t></w:r></w:p></w:tc></w:tr>""")
    assert cells["text"] == "Current\n\nRetained" and not cells["issues"]
    assert [(b["table"], b["row"], b["column"], b["location"]) for b in cells["blocks"]] == [
        (1, 1, 3, main + "#w:p[4]"), (1, 1, 4, main + "#w:p[5]"),
    ]
    assert not read(f"<w:tr>{cell}</w:tr>", status=1)["blocks"]
    continuation = rows.replace("<w:vMerge/>", "<w:vMerge/>" + cell_del)
    continuation = continuation.replace("<w:p/>", "<w:p><w:r><w:t>Old</w:t></w:r></w:p>", 1)
    assert read(continuation) == result
    # Spans are metadata. Only physical cells should cost memory.
    wide = read(rows.replace(span, '<w:gridSpan w:val="9999999"/>'))
    assert wide["blocks"][0]["column_span"] == 9999999 and wide["blocks"][2]["column"] == 10000001
    extra = read(rows.replace("<w:p/>", "<w:p><w:r><w:t>Old</w:t></w:r></w:p>", 1), status=1)
    value = extra["blocks"][3]
    assert value["text"] == "Old" and value["merge_continuation"] and "column_span" not in value
    assert len(extra["issues"]) == 1 and main + "#w:p[4]" in extra["issues"][0]
    for bad in (
        rows.replace(span, "", 1), rows.replace(before, "", 1),
        rows.replace('w:val="restart"', 'w:val="continue"'), rows.replace('w:val="continue"', 'w:val="bad"'),
        rows.replace(span, '<w:gridSpan w:val="0"/>'), rows.replace("<w:vMerge/>", ""),
    ):
        read(bad, status=2)


def slide_tables(slides, main, parts):
    # DrawingML uses four physical cells for a 2x2 merged label.
    # Cells at the right and bottom edges repeat one of the spans.
    rows = """
        <a:tr><a:tc rowSpan="2" gridSpan="2"><a:p><a:r><a:t>West</a:t></a:r></a:p></a:tc>
          <a:tc hMerge="true" rowSpan="2"><a:p/></a:tc>
          <a:tc><a:p><a:r><a:t>12</a:t></a:r></a:p></a:tc></a:tr>
        <a:tr><a:tc vMerge="1" gridSpan="2"><a:p/></a:tc><a:tc hMerge="1" vMerge="1"><a:p/></a:tc>
          <a:tc><a:p><a:r><a:t>18</a:t></a:r></a:p></a:tc></a:tr>"""

    def read(data, status=0):
        body = f'<p:sld xmlns:p="{P}" xmlns:a="{A}"><a:tbl>{data}</a:tbl></p:sld>'
        archive(slides, main, {**parts, "ppt/slides/b.xml": body})
        return run("read", slides, status=status)

    blocks = read(rows)["blocks"]
    assert [(b["text"], b["row"], b["column"]) for b in blocks[:-1]] == [
        ("West", 1, 1), ("12", 1, 3), ("18", 2, 3)
    ]
    assert blocks[0]["row_span"] == blocks[0]["column_span"] == 2
    assert "row_span" not in blocks[1] and "column_span" not in blocks[1]
    extra = read(rows.replace("<a:p/>", "<a:p><a:r><a:t>Old</a:t></a:r></a:p>", 1), status=1)
    value = extra["blocks"][1]
    assert value["text"] == "Old" and value["merge_continuation"] and "row_span" not in value
    assert len(extra["issues"]) == 1 and "ppt/slides/b.xml#a:p[2]" in extra["issues"][0]
    crossing = rows.replace('rowSpan="2" gridSpan="2"', "").replace('hMerge="true"', "")
    crossing = crossing.replace('vMerge="1"', "", 1)
    for bad in (
        crossing,  # A horizontal merge intersects a vertical merge from the row above.
        rows.replace('rowSpan="2"', 'rowSpan="3"'),
        rows.replace('rowSpan="2"', 'rowSpan="-1"'),
        rows.replace('gridSpan="2"', 'gridSpan="9999999"'),
        rows.replace('hMerge="true"', 'hMerge="bad"'),
        rows.replace('vMerge="1"', 'vMerge="0"'),
        rows.replace('hMerge="true" rowSpan="2"', 'hMerge="true" rowSpan="3"'),
        rows.replace('<a:tc hMerge="1" vMerge="1"><a:p/></a:tc>', ""),
        rows.replace('<a:tc rowSpan="2"', '<a:tc hMerge="1" rowSpan="2"'),
    ):
        read(bad, status=2)


def chart_sheets(book, main):
    """A standalone chart between two worksheets must leave both grids readable."""
    # Reduced from an XlsxWriter workbook, with the relationship order reversed.
    west = "worksheets/sheet1.xml"
    chart = "chartsheets/sheet1.xml"
    east = "worksheets/sheet2.xml"
    rels = "xl/_rels/workbook.xml.rels"
    tabs = """<sheet name="West" sheetId="1" r:id="r3"/>
        <sheet name="Overview" sheetId="2" r:id="r2"/>
        <sheet name="East" sheetId="3" r:id="r1"/>"""

    def workbook(sheets):
        return f'<workbook xmlns="{X}" xmlns:r="{REL}"><sheets>{sheets}</sheets></workbook>'

    parts = {
        main: workbook(tabs),
        rels: relations(
            ("worksheet", east), ("chartsheet", chart), ("worksheet", west),
            ("sharedStrings", "sharedStrings.xml"),
        ),
        "xl/sharedStrings.xml": f'<sst xmlns="{X}"><si><t>Shipments</t></si></sst>',
        "xl/" + chart: f'<chartsheet xmlns="{X}" xmlns:r="{REL}"><drawing r:id="rId1"/></chartsheet>',
        "xl/" + west: f"""<worksheet xmlns="{X}"><sheetData>
            <row r="3"><c r="B3" t="s"><v>0</v></c></row>
            <row r="4"><c r="B4"><v>9</v></c></row>
            <row r="5"><c r="B5"><v>12</v></c></row></sheetData></worksheet>""",
        "xl/" + east: f"""<worksheet xmlns="{X}"><sheetData>
            <row r="5"><c r="C5" t="s"><v>0</v></c><c r="D5"><v>16</v></c></row>
            </sheetData></worksheet>""",
    }
    archive(book, main, parts)
    result = run("read", book)
    assert not result["issues"]
    assert [(b["sheet"], b["cell"], b["text"]) for b in result["blocks"]] == [
        ("West", "B3", "Shipments"), ("West", "B4", "9"), ("West", "B5", "12"),
        ("East", "C5", "Shipments"), ("East", "D5", "16"),
    ]
    assert result["blocks"][-1]["location"] == "xl/" + east + "#D5"
    archive(book, main, {**parts, main: workbook('<sheet name="Overview" sheetId="2" r:id="r2"/>')})
    assert not run("read", book, status=1)["blocks"]
    for bad in (
        {main: workbook(tabs.replace('r:id="r1"', 'r:id="r2"'))},
        {main: workbook(tabs.replace('r:id="r2"', 'r:id="r4"'))},
        {rels: parts[rels].replace(chart, "chartsheets/missing.xml")},
        {rels: parts[rels].replace(f'Target="{chart}"', f'TargetMode="External" Target="{chart}"')},
        {"xl/" + chart: parts["xl/" + west]},
    ):
        archive(book, main, {**parts, **bad})
        run("read", book, status=2)


def empty_inline_strings(book, main, parts):
    """openpyxl writes empty inline strings without an <is> element."""
    part = "xl/sheet.xml"

    def read(rows, status=0):
        sheet = f'<worksheet xmlns="{X}"><sheetData>{rows}</sheetData></worksheet>'
        archive(book, main, {**parts, part: sheet})
        return run("read", book, status=status)

    blank = '<c r="B2" t="inlineStr"></c>'
    rows = f"""<row r="2"><c t="inlineStr"><is><t>AC-12</t></is></c>{blank}<c><v>0</v></c></row>
        <row><c t="inlineStr"/><c t="inlineStr"><is><t/></is></c><c><v>4</v></c>
        <c t="inlineStr"><is><t xml:space="preserve"> </t></is></c></row>"""
    report = read(rows)
    assert not report["issues"]
    assert [(b["cell"], b["text"], b["location"]) for b in report["blocks"]] == [
        ("A2", "AC-12", part + "#A2"),
        ("C2", "0", part + "#C2"),
        ("C3", "4", part + "#C3"),
        ("D3", " ", part + "#D3"),
    ]
    empty = read(f'<row r="2">{blank}</row>', status=1)
    assert not empty["blocks"] and not empty["issues"]
    # A blank still owns its address. Never discard a malformed payload as blank.
    for replacement in (
        blank + '<c r="B2"><v>9</v></c>',
        '<c t="inlineStr"><v>9</v></c>',
        '<c t="inlineStr">9</c>',
        '<c t="inlineStr">&#160;</c>',
    ):
        read(rows.replace(blank, replacement), status=2)


def merged_labels(book, main):
    """Keep a merged header distinct from a header followed by empty cells."""
    rows = """<row><c/><c t="inlineStr"><is><t>Orders</t></is></c><c/></row>
        <row><c t="s"><v>0</v></c><c><v>160</v></c></row>
        <row><c/><c><v>180</v></c></row>
        <row><c><f>SUM(B2:B3)</f><v>340</v></c></row>"""

    def read(ranges, data=rows, status=0):
        merges = "".join(f'<mergeCell ref="{ref}"/>' for ref in ranges)
        archive(book, main, {
            main: f'<workbook xmlns="{X}" xmlns:r="{REL}"><sheets><sheet name="Stock" r:id="r1"/>'
                  '<sheet name="Other" r:id="r2"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels": relations(
                ("worksheet", "stock.xml"), ("worksheet", "other.xml"), ("sharedStrings", "strings.xml")
            ),
            "xl/strings.xml": f'<sst xmlns="{X}"><si><r><t>We</t></r><r><t>st</t></r></si></sst>',
            "xl/stock.xml": f'<worksheet xmlns="{X}"><sheetData>{data}</sheetData>'
                            f'<mergeCells>{merges}</mergeCells></worksheet>',
            "xl/other.xml": f'<worksheet xmlns="{X}"><sheetData><row><c r="B1"><v>1</v></c></row>'
                            '</sheetData></worksheet>',
        })
        return run("read", book, status=status)

    plain = read([])
    merged = read(["A4:B4", "A2:A3", "B1:C1", "D1"])
    assert merged["text"] == plain["text"] == "Orders\n\nWest\n\n160\n\n180\n\n340\n\n1"
    assert [b.pop("merged_range", None) for b in merged["blocks"]] == [
        "B1:C1", "A2:A3", None, None, "A4:B4", None,
    ]
    assert merged["blocks"] == plain["blocks"]
    full = read(["A1:XFD1048576"], '<row><c><v>0</v></c></row>')
    assert full["blocks"][0]["merged_range"] == "A1:XFD1048576"

    # Keep stored values and warn if the merged display can hide one.
    extra = read(["B1:C1"], rows.replace("</is></c><c/>", "</is></c><c><v>19</v></c>"), status=1)
    assert len(extra["issues"]) == 1 and "xl/stock.xml#C1" in extra["issues"][0]
    assert extra["blocks"][1]["text"] == "19" and extra["blocks"][1]["merged_range"] == "B1:C1"
    for bad in (
        ["A1:B2", "B2:C3"], ["A1:B2", "A1:B2"], ["B1:C9", "A2:D3"], ["C2:A2"], ["A3:A2"],
        [""], ["A1:"], ["A1:B2:C3"], ["A0:B1"], ["A1:XFE1"], ["A1:A1048577"],
    ):
        read(bad, status=2)
    read([f"D{i}:E{i}" for i in range(1, 10002)], status=2)


def array_formulas(book, main):
    """Only the top-left cell has a formula. All stored results are caches."""
    def read(rows, status=0):
        archive(book, main, {
            main: f'<workbook xmlns="{X}" xmlns:r="{REL}"><sheets><sheet name="Stock" r:id="r1"/>'
                  '<sheet name="Other" r:id="r2"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels": relations(("worksheet", "stock.xml"), ("worksheet", "other.xml")),
            "xl/stock.xml": f'<worksheet xmlns="{X}"><sheetData>{rows}</sheetData></worksheet>',
            "xl/other.xml": f'<worksheet xmlns="{X}"><sheetData><row><c r="B1"><v>0</v></c></row>'
                            '</sheetData></worksheet>',
        })
        return run("read", book, status=status)

    area = '<f t="array" ref="A1:B2">C6:D7*2</f>'
    rows = (f'<row><c>{area}<v>12</v></c><c><v>0</v></c><c><v>0</v></c></row>'
            '<row><c t="b"><v>1</v></c><c t="str"><v> east </v></c><c><f>4+3</f><v>7</v></c></row>'
            '<row><c><v>10</v></c><c><f t="array" ref="B3">C6*2</f><v>12</v></c></row>')
    report = read(rows)
    cells = report["blocks"]
    assert not report["issues"] and [b["text"] for b in cells] == [
        "12", "0", "0", "true", " east ", "7", "10", "12", "0"
    ]
    assert [b["confidence"] for b in cells] == [55, 55, 85, 55, 55, 55, 85, 55, 85]
    assert all(b["reason"] == cells[0 if b["confidence"] == 55 else 2]["reason"] for b in cells)
    assert cells[-1]["sheet"] == "Other" and cells[-1]["cell"] == "B1"
    sparse = read('<row><c><f t="array" ref="A1:XFD1048576">1</f></c></row>'
                  '<row r="1048576"><c r="XFD1048576"><v>7</v></c></row>', status=1)
    assert sparse["issues"] == ["xl/stock.xml#A1 missing formula cache"]
    assert sparse["blocks"][0]["confidence"] == 55 and len(sparse["blocks"]) == 2
    error = read(rows.replace('t="b"><v>1', 't="e"><v>#DIV/0!'), status=1)
    assert error["issues"] == ["xl/stock.xml#A2 cell error"]
    for bad in ("B1:C2", "A1:B3", "A1:", "", "A1:XFE1", "A1:A1048577"):
        read(rows.replace("A1:B2", bad), status=2)
    read(rows.replace('ref="B3"', 'ref="B3:A3"'), status=2)


def charts(slides, main, base):
    parts = dict(base)
    slide = "ppt/slides/b.xml"
    rels = "ppt/slides/_rels/b.xml.rels"
    chart = "ppt/charts/sales.xml"
    parts[slide] = f"""<sld xmlns="{P}" xmlns:a="{A}" xmlns:c="{C}" xmlns:r="{REL}">
        <a:tbl><a:tr><a:tc gridSpan="2"><a:p><a:r><a:t>Area</a:t></a:r></a:p></a:tc>
        <a:tc hMerge="1"><a:p/></a:tc><a:tc><a:p><a:r><a:t>West</a:t></a:r></a:p></a:tc>
        </a:tr></a:tbl><c:chart r:id="r1"/></sld>"""
    parts[rels] = relations(("chart", "../charts/sales.xml"))
    data = f"""<c:chartSpace xmlns:c="{C}" xmlns:a="{A}"><c:chart>
        <c:title><c:tx><c:rich><a:p><a:r><a:t>Loads</a:t></a:r></a:p></c:rich></c:tx></c:title>
        <c:plotArea><c:barChart><c:ser>
        <c:tx><c:v>Freight</c:v></c:tx>
        <c:cat><c:strLit><c:pt idx="2"><c:v>East</c:v></c:pt></c:strLit></c:cat>
        <c:val><c:numRef><c:f>Sheet1!$B$1</c:f><c:numCache>
        <c:pt idx="2"><c:v>0</c:v></c:pt><c:pt idx="5"><c:v>14</c:v></c:pt>
        </c:numCache></c:numRef></c:val>
        </c:ser></c:barChart></c:plotArea></c:chart></c:chartSpace>"""
    parts[chart] = data
    archive(slides, main, parts)
    blocks = run("read", slides)["blocks"]
    assert [(b["text"], b["column"]) for b in blocks[:2]] == [("Area", 1), ("West", 3)]
    assert blocks[2]["chart"] == 1 and blocks[2]["text"] == "Loads"
    assert [
        (b["slide"], b["chart"], b["series"], b["field"], b.get("point"), b["text"]) for b in blocks[3:-1]
    ] == [
        (1, 1, 1, "tx", None, "Freight"),
        (1, 1, 1, "cat", 2, "East"),
        (1, 1, 1, "val", 2, "0"),
        (1, 1, 1, "val", 5, "14"),
    ]
    assert blocks[5]["location"].startswith(chart + "#") and blocks[5]["confidence"] == 55
    assert blocks[-1]["slide"] == 2 and blocks[-1]["text"] == "a"
    speaker_notes(slides, main, parts, blocks)
    parts[chart] = data.replace("numCache", "unsupported")
    archive(slides, main, parts)
    assert run("read", slides, status=1)["issues"]
    for bad in ('idx="2"', 'idx="-1"', 'idx="9999999999"'):
        parts[chart] = data.replace('idx="5"', bad)
        archive(slides, main, parts)
        run("read", slides, status=2)
    parts[chart] = data
    target = '<c:chart r:id="r1"/>'
    archive(slides, main, {**parts, slide: parts[slide].replace(target, target * 257)})
    run("read", slides, status=2)
    external = parts[rels].replace('Target="', 'TargetMode="External" Target="')
    archive(slides, main, {**parts, rels: external})
    run("read", slides, status=2)
    for bad in ("../../charts/sales.xml", "https://example.invalid/chart.xml", "../charts/../../other.xml"):
        parts[rels] = relations(("chart", bad))
        archive(slides, main, parts)
        run("read", slides, status=2)


def speaker_notes(slides, main, base, ordinary):
    # Use different part names and reverse slide order. Neither filename
    # suffixes nor ZIP ordering identify the corresponding notes page.
    first = "ppt/notesSlides/brief.xml"
    second = "ppt/notesSlides/closing.xml"
    rels = "ppt/slides/_rels/b.xml.rels"
    other = "ppt/slides/_rels/a.xml.rels"
    chart = ("chart", "../charts/sales.xml")
    note = ("notesSlide", "../notesSlides/brief.xml")

    def shape(kind, text):
        return f"""<p:sp><p:nvSpPr><p:nvPr><p:ph type="{kind}"/></p:nvPr></p:nvSpPr>
            <p:txBody>{text}</p:txBody></p:sp>"""

    def paragraph(text):
        return f"<a:p><a:r><a:t>{text}</a:t></a:r></a:p>"

    def page(content):
        footer = shape("ftr", paragraph("Ignore footer"))
        return f"""<p:notes xmlns:p="{P}" xmlns:a="{A}"><p:cSld><p:spTree>
            {footer}{content}</p:spTree></p:cSld></p:notes>"""

    split = "<a:p><a:r><a:t>東京</a:t></a:r><a:br/><a:r><a:t>Bay</a:t></a:r></a:p>"
    body = shape("body", paragraph("Private") + split)
    parts = {
        **base,
        rels: relations(chart, note),
        other: relations(("notesSlide", "/" + second)),
        second: page(shape("body", paragraph("Final"))),
        first: page(body + shape("sldNum", paragraph("Ignore number"))),
        "ppt/notesSlides/notesSlide1.xml": page(shape("body", paragraph("Unreferenced"))),
    }
    archive(slides, main, parts)
    assert run("read", slides)["blocks"] == ordinary
    result = run("read", slides, "--speaker-notes")
    blocks = result["blocks"]
    assert [b for b in blocks if "note" not in b] == ordinary
    assert [(b["slide"], b["text"], b["location"]) for b in blocks if b.get("note") == "speaker"] == [
        (1, "Private", first + "#a:p[2]"),
        (1, "東京\nBay", first + "#a:p[3]"),
        (2, "Final", second + "#a:p[2]"),
    ]
    assert result["text"].endswith("14\n\nPrivate\n\n東京\nBay\n\na\n\nFinal")
    archive(slides, main, {**parts, first: page(shape("body", "<a:p/>")), second: page("")})
    assert run("read", slides, "--speaker-notes")["blocks"] == ordinary

    for bad in [
        {rels: relations(chart, note, note)},
        {rels: relations(note, chart)},  # A chart reference cannot address a notes part.
        {other: relations(note)},  # A notes part belongs to only one slide.
        {other: parts[other].replace('Target="', 'TargetMode="External" Target="')},
        {other: relations(("notesSlide", "https://example.invalid/out.xml"))},
        {other: relations(("notesSlide", "../notesSlides/../../escape.xml"))},
        {other: relations(("notesSlide", "../notesSlides/missing.xml"))},
        {first: page(body * 2)},
        {first: f'<p:sld xmlns:p="{P}"/>'},
        {first: page(shape("body", "".join(paragraph(str(i)) for i in range(10001))))},
    ]:
        archive(slides, main, {**parts, **bad})
        run("read", slides, "--speaker-notes", status=2)
    assert run("read", slides)["blocks"] == ordinary


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        for check in (queries, html, structured, pdf, office):
            check(Path(directory))
    print("Document readers, selectors, evidence and native schema checks passed")
