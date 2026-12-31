"""PDF and transitional Office Open XML text readers. Never unpack to disk."""

import re
from io import BytesIO
from pathlib import PurePosixPath
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from lxml import etree

from .common import MIB, Document, evidence, parse, require


def pdf(data):
    from pypdf import PdfReader, apply_configuration

    doc = Document("pdf")
    with apply_configuration(
        jbig2dec_binary=None,
        disable_legacy_handling=True,
        page_tree_maximum_entries=1024,
        maximum_declared_stream_length=16 * MIB,
        array_based_stream_maximum_output_length=16 * MIB,
        stream_decoding_work_maximum_length=32 * MIB,
        zlib_maximum_output_length=16 * MIB,
        brotli_maximum_output_length=16 * MIB,
        lzw_maximum_output_length=16 * MIB,
        run_length_maximum_output_length=16 * MIB,
        ascii85_maximum_output_length=16 * MIB,
    ):
        reader = PdfReader(BytesIO(data), strict=True)
        require(not reader.is_encrypted, "encrypted PDF")
        require(len(reader.pages) <= 256, "too many PDF pages")
        info = reader.metadata or {}
        for key in (
            "Title",
            "Author",
            "Subject",
            "Keywords",
            "Creator",
            "Producer",
            "CreationDate",
            "ModDate",
        ):
            value = info.get("/" + key)
            if isinstance(value, str):
                doc.field(
                    key.lower(),
                    value.strip(),
                    evidence("/Info/" + key, "PDF Info", 90, "Declared PDF metadata"),
                )
        for i, page in enumerate(reader.pages, 1):
            text = page.extract_text()
            if not text.strip():
                doc.result["issues"].append(f"page {i} has no extractable text")
            doc.block(
                text,
                evidence(f"page[{i}]", "PDF text", 65, "Text operators, reading order and glyphs may vary"),
            )
    return doc.finish()


REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
NS = {
    "r": REL.rstrip("/"),
    "pkg": "http://schemas.openxmlformats.org/package/2006/relationships",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
}


def tag(key):
    prefix, local = key.split(":")
    return "{" + NS[prefix] + "}" + local


def valid_name(name):
    return (
        name
        and not name.startswith("/")
        and "\\" not in name
        and ":" not in name
        and all(part not in ("", ".", "..") for part in name.split("/"))
    )


class Package:
    def __init__(self, archive):
        self.archive = archive
        self.remaining = 32 * MIB
        members = archive.infolist()
        require(len(members) <= 2048, "too many archive members")
        require(sum(m.file_size for m in members) <= self.remaining, "expanded archive too large")
        names = set()
        for m in members:
            name = m.filename.removesuffix("/")
            require(
                valid_name(name) and m.orig_filename == m.filename and name.casefold() not in names,
                "unsafe or duplicate archive member",
            )
            names.add(name.casefold())
            require(
                m.compress_type in (ZIP_STORED, ZIP_DEFLATED) and not m.flag_bits & 1,
                "unsupported compression or encryption",
            )
            require(
                m.file_size <= 8 * MIB and m.file_size <= 200 * max(m.compress_size, 1),
                "oversized or highly compressed archive member",
            )

    def xml(self, name, expected):
        require(name in self.archive.NameToInfo, "missing Office part")
        with self.archive.open(name) as member:
            data = member.read(min(8 * MIB, self.remaining) + 1)
        self.remaining -= len(data)
        require(
            self.remaining >= 0 and len(data) == self.archive.getinfo(name).file_size,
            "Office part read limit or invalid size",
        )
        root = parse(data, xml=True)
        require(root.tag == tag(expected), "unexpected Office XML root")
        return root

    def relationships(self, main, kinds):
        base = PurePosixPath(main)
        part = str(base.parent / "_rels" / (base.name + ".rels"))
        rels = self.xml(part, "pkg:Relationships")
        results = {}
        for rel in rels.findall("pkg:Relationship", NS):
            key, kind = rel.get("Id"), rel.get("Type", "").removeprefix(REL)
            if kind not in kinds or rel.get("Type") != REL + kind:
                continue
            target = rel.get("Target", "")
            path = target[1:] if target.startswith("/") else str(base.parent / target)
            require(
                key
                and key not in results
                and rel.get("TargetMode", "Internal") == "Internal"
                and valid_name(path),
                "invalid or external Office relationship",
            )
            results[key] = (kind, path)
        return results


def properties(doc, package):
    part = "docProps/core.xml"
    if part not in package.archive.NameToInfo:
        return
    root = package.xml(part, "cp:coreProperties")
    for key in (
        "dc:title",
        "dc:creator",
        "dc:subject",
        "dc:description",
        "dc:language",
        "cp:keywords",
        "cp:lastModifiedBy",
        "dcterms:created",
        "dcterms:modified",
    ):
        name = key.split(":")[1]
        doc.field(
            "author" if name == "creator" else name,
            root.findtext(key, namespaces=NS),
            evidence(part + "#" + key, "Office core properties", 90, "Declared metadata"),
        )


def paragraphs(doc, root, part, prefix, **extra):
    paragraph, text, run = (tag(prefix + ":" + key) for key in ("p", "t", "r"))
    controls = {tag(prefix + ":br"): "\n", tag(prefix + ":tab"): "\t"}
    if prefix == "w":
        # Match python-docx plain text. Keep a visible hyphen and a separator
        # for a positioned tab without guessing its width or leader pattern.
        controls.update({tag("w:noBreakHyphen"): "-", tag("w:ptab"): "\t", tag("w:cr"): "\n"})
    for i, p in enumerate(root.iter(paragraph), 1):
        pieces = []
        walker = etree.iterwalk(p, events=("start",))
        for _, node in walker:
            # Word text boxes can nest a paragraph inside another paragraph.
            # The outer iterator already emits each inner paragraph separately.
            if node is not p and node.tag == paragraph:
                walker.skip_subtree()
            elif node.tag == text:
                pieces.append(node.text or "")
            elif node.tag in controls:
                # Word also uses w:tab in paragraph properties to define tab stops.
                if prefix != "w" or node.getparent().tag == run:
                    pieces.append(controls[node.tag])
        doc.block(
            "".join(pieces),
            evidence(f"{part}#{prefix}:p[{i}]", "paragraph", 85, "Text runs in XML order"),
            **extra,
        )


def rich_string(node):
    return "".join(t.text or "" for t in node.xpath("x:t | x:r/x:t", namespaces=NS))


def worksheet(doc, root, part, strings, name):
    addresses = set()
    require(root.find("x:sheetData", NS) is not None, "missing worksheet data")
    for cell in root.iterfind("x:sheetData/x:row/x:c", NS):
        ref, kind = cell.get("r", ""), cell.get("t", "n")
        require(re.fullmatch("[A-Z]{1,3}[1-9][0-9]{0,6}", ref), "missing or malformed cell address")
        require(ref not in addresses, "duplicate cell address")
        addresses.add(ref)
        value = cell.findtext("x:v", namespaces=NS)
        cached = cell.find("x:f", NS) is not None
        location = f"{part}#{ref}"
        if cached and not value:
            doc.result["issues"].append(f"{location} missing formula cache")
            continue
        if kind == "inlineStr":
            inline = cell.find("x:is", NS)
            require(inline is not None, "missing inline string")
            value = rich_string(inline)
        elif kind == "s":
            require(value and value.isdecimal() and int(value) < len(strings), "invalid shared string index")
            value = strings[int(value)]
        elif kind == "e":
            doc.result["issues"].append(f"{location} cell error")
            continue
        elif kind == "b":
            require(value in ("0", "1"), "invalid boolean")
            value = "true" if value == "1" else "false"
        else:
            require(kind in ("n", "d", "str"), "unsupported cell type")
        reason = (
            "Cached formula result may be stale" if cached else "Stored cell value without display formatting"
        )
        doc.block(
            value or "",
            evidence(location, "cell", 55 if cached else 85, reason),
            sheet=name,
            cell=ref,
            strip=False,
        )


def ordered_parts(doc, package, main, slides):
    root = package.xml(main, "p:presentation" if slides else "x:workbook")
    kind = "slide" if slides else "worksheet"
    rels = package.relationships(main, {kind, "sharedStrings"})
    strings = []
    if not slides:
        shared = [path for rel, path in rels.values() if rel == "sharedStrings"]
        require(len(shared) <= 1, "multiple string tables")
        if shared:
            strings = [rich_string(si) for si in package.xml(shared[0], "x:sst").findall("x:si", NS)]
    items = root.findall("p:sldIdLst/p:sldId" if slides else "x:sheets/x:sheet", NS)
    require(0 < len(items) <= 256, "missing or excessive slides or sheets")
    seen = set()
    for i, item in enumerate(items, 1):
        source, part = rels.get(item.get(tag("r:id")), (None, None))
        require(source == kind and part not in seen, "missing or duplicate slide or sheet")
        seen.add(part)
        if slides:
            paragraphs(doc, package.xml(part, "p:sld"), part, "a", slide=i)
        else:
            require(item.get("name"), "missing sheet name")
            worksheet(doc, package.xml(part, "x:worksheet"), part, strings, item.get("name"))


def read(kind, data):
    if kind == "pdf":
        return pdf(data)
    doc = Document(kind)
    with ZipFile(BytesIO(data)) as archive:
        package = Package(archive)
        properties(doc, package)
        rels = package.relationships("", {"officeDocument"})
        require(len(rels) == 1, "missing or ambiguous main document")
        _, main = next(iter(rels.values()))
        if kind == "docx":
            root = package.xml(main, "w:document")
            body = root.find("w:body", NS)
            require(body is not None, "missing document body")
            paragraphs(doc, body, main, "w")
        else:
            ordered_parts(doc, package, main, kind == "pptx")
    return doc.finish()
