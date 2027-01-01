"""PDF and transitional Office Open XML text readers. Never unpack to disk."""

import re
from io import BytesIO
from pathlib import PurePosixPath
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from lxml import etree

from .common import MAX_ITEMS, MIB, Document, evidence, parse, require


def pdf(data, *, ocr=False):
    from pypdf import PdfReader, apply_configuration

    fallback = None
    if ocr:
        from .ocr import PdfOcr

        fallback = PdfOcr(data)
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
            # Widget values need not appear in the page content stream. Avoid
            # disclosing hidden, stale or password values from form dictionaries.
            annotations = page.annotations or ()
            require(len(annotations) <= MAX_ITEMS, "too many PDF annotations")
            if any(
                isinstance(obj := ref.get_object(), dict) and obj.get("/Subtype") == "/Widget"
                for ref in annotations
            ):
                doc.result["issues"].append(f"page {i} has form widgets; values may be missing")
            if not text.strip():
                if fallback is None:
                    doc.result["issues"].append(f"page {i} has no extractable text")
                else:
                    fallback.page(doc, i)
                continue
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
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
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
        self.charts = 0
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

    def relationships(self, main, kinds, *, optional=False):
        base = PurePosixPath(main)
        part = str(base.parent / "_rels" / (base.name + ".rels"))
        if optional and part not in self.archive.NameToInfo:
            return {}
        rels = self.xml(part, "pkg:Relationships")
        results = {}
        for rel in rels.findall("pkg:Relationship", NS):
            key, kind = rel.get("Id"), rel.get("Type", "").removeprefix(REL)
            if kind not in kinds or rel.get("Type") != REL + kind:
                continue
            target = rel.get("Target", "")
            # A slide can refer to a sibling charts or notesSlides folder.
            # Allow only one parent hop to the matching folder.
            sibling = {"chart": "charts", "notesSlide": "notesSlides"}.get(kind)
            if sibling and target.startswith(f"../{sibling}/") and len(base.parts) >= 3:
                path = str(base.parent.parent / target[3:])
            else:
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


WORD_WRAPPERS = {tag("w:sdt"), tag("w:sdtContent"), tag("w:customXml")}


def word_children(parent, target):
    # Word can wrap a row or cell in a content control or custom XML.
    # Do not descend into nested tables or revision history in properties.
    walker = etree.iterwalk(parent, events=("start",))
    for _, node in walker:
        if node is parent or node.tag in WORD_WRAPPERS:
            continue
        walker.skip_subtree()
        if node.tag == target:
            yield node


def table_span(raw):
    require(re.fullmatch("[0-9]{1,7}", raw) and int(raw) > 0, "invalid table span")
    return int(raw)


def word_cell(cell, position, previous, current):
    span = cell.find("w:tcPr/w:gridSpan", NS)
    width = table_span(span.get(tag("w:val"), "")) if span is not None else 1
    merge = cell.find("w:tcPr/w:vMerge", NS)
    if merge is not None:
        # A continuation must cover the same grid columns in the next
        # physical row. Track only the origin, never expand a wide cell.
        key = (position["column"], width)
        mode = merge.get(tag("w:val"), "continue")
        if mode == "restart":
            current[key] = position
        else:
            require(mode == "continue" and key in previous, "invalid vertical table merge")
            origin = current[key] = previous[key]
            origin["row_span"] = position["row"] - origin["row"] + 1
            position["merge_continuation"] = True
    if width > 1 and "merge_continuation" not in position:
        position["column_span"] = width
    return width


def word_table(grid, table, positions):
    previous = {}
    for row, tr in enumerate(word_children(grid, tag("w:tr")), 1):
        current = {}
        column = 1
        before = tr.find("w:trPr/w:gridBefore", NS)
        if before is not None:
            raw = before.get(tag("w:val"), "")
            require(re.fullmatch("[0-9]{1,7}", raw), "invalid leading table columns")
            column += int(raw)
        for cell in word_children(tr, tag("w:tc")):
            position = positions[cell] = {"table": table, "row": row, "column": column}
            column += word_cell(cell, position, previous, current)
        previous = current


def drawing_table(grid, table, positions):
    # DrawingML retains a physical cell at every position. Track the origin
    # above and to the left, rejecting contradictory or incomplete merges.
    above = {}
    for row, tr in enumerate(grid.iterchildren(tag("a:tr")), 1):
        below = {}
        left = None
        for column, cell in enumerate(tr.iterchildren(tag("a:tc")), 1):
            position = positions[cell] = {"table": table, "row": row, "column": column}
            top = above.pop(column, None)
            for key, neighbor in (("hMerge", left), ("vMerge", top)):
                allowed = ("0", "false") if neighbor is None else ("1", "true")
                require(cell.get(key, "0") in allowed, "inconsistent table merge flag")
            width = table_span(cell.get("gridSpan", "1"))
            height = table_span(cell.get("rowSpan", "1"))
            origin = left or top
            if origin is None:
                origin = position
                if width > 1:
                    origin["column_span"] = width
                if height > 1:
                    origin["row_span"] = height
            else:
                require(left is None or top is None or left is top, "overlapping table spans")
                # The left and top edges may repeat the corresponding span.
                require(
                    (width == 1 or (left is None and width == origin.get("column_span", 1)))
                    and (height == 1 or (top is None and height == origin.get("row_span", 1))),
                    "inconsistent table span",
                )
                position["merge_continuation"] = True
            left = origin if column < origin["column"] + origin.get("column_span", 1) - 1 else None
            if row < origin["row"] + origin.get("row_span", 1) - 1:
                below[column] = origin
        require(left is None and not above, "table span outside row")
        above = below
    require(not above, "table span outside grid")


def table_positions(root, prefix):
    """Index physical cells, including empty ones, once per XML part."""
    positions = {}
    index_table = word_table if prefix == "w" else drawing_table
    for table, grid in enumerate(root.iter(tag(prefix + ":tbl")), 1):
        index_table(grid, table, positions)
    return positions


def removed_word_content(root):
    # Row and cell deletions live in current properties. Ignore earlier
    # properties in change history and preserve the grid for source locations.
    removed = set(root.iter(tag("w:del"), tag("w:moveFrom"), tag("w:cellDel")))
    if removed:
        removed.update(root.xpath(".//w:tr[w:trPr/w:del] | .//w:tc[w:tcPr/w:cellDel]", namespaces=NS))
    return removed


NOTE_REFS = {tag(f"w:{kind}Reference"): kind for kind in ("footnote", "endnote")}


def note_id(node):
    value = node.get(tag("w:id"), "")
    require(re.fullmatch("[+-]?[0-9]{1,10}", value), "missing or invalid note ID")
    return int(value)


# Never concatenate descendants of a layout we don't understand. For
# example, the stacked pair in a noBar fraction need not mean division.
MATH_ARGS = {
    tag("m:f"): ("num", "den"),
    tag("m:sSub"): ("e", "sub"),
    tag("m:sSup"): ("e", "sup"),
    tag("m:sSubSup"): ("e", "sub", "sup"),
}


def math_group(text):
    if text.isdecimal() or (len(text) == 1 and text.isalpha()):
        return text
    return f"({text})"


def math_layout(node, removed, depth):
    args = MATH_ARGS[node.tag]
    children = [c for c in node if isinstance(c.tag, str) and c not in removed]
    if children and children[0].tag == node.tag + "Pr":
        props = children.pop(0)
        if node.tag == tag("m:f"):
            types = props.findall("m:type", NS)
            if len(types) > 1 or (types and types[0].get(tag("m:val")) not in ("bar", "lin", "skw")):
                return None
    if [c.tag for c in children] != [tag("m:" + key) for key in args]:
        return None
    values = [math_text(c, removed, depth + 1) for c in children]
    if not all(value and value.strip() for value in values):
        return None
    base = math_group(values[0])
    if node.tag == tag("m:f"):
        return f"({base}/{math_group(values[1])})"
    for kind, value in zip(args[1:], values[1:], strict=True):
        base += ("_" if kind == "sub" else "^") + "{" + value + "}"
    return base


def math_text(parent, removed, depth=0):
    """Render a supported Office Math expression or withhold it as a whole."""
    if depth > 8:
        return None
    pieces = []
    for node in parent:
        if not isinstance(node.tag, str) or node in removed or node.tag == tag("m:argPr"):
            continue
        if node.tag in (tag("m:r"), tag("w:r")):
            for child in node:
                if not isinstance(child.tag, str) or child in removed:
                    continue
                if child.tag in (tag("m:t"), tag("w:t")) and not len(child):
                    pieces.append(child.text or "")
                elif child.tag not in (tag("m:rPr"), tag("w:rPr")):
                    return None
            continue
        if node.tag in (tag("w:ins"), tag("w:moveTo")):
            value = math_text(node, removed, depth + 1)
        elif node.tag in MATH_ARGS:
            value = math_layout(node, removed, depth)
        else:
            return None
        if value is None:
            return None
        pieces.append(value)
    return "".join(pieces)


# Selected Adobe Symbol codes checked against Pandoc's DOCX reader. These
# are font-specific slots, not Unicode values or a general private-use map.
WORD_SYMBOLS = {
    **dict(enumerate("∗+,−./0123456789:;<=>", 0x2A)),
    **dict(enumerate("αβχδεφγηιϕκλμνοπθρστυϖωξψζ", 0x61)),
    **dict(enumerate("′≤∕∞", 0xA2)),
    **dict(enumerate("↔←↑→↓°±″≥×∝∂•÷≠≡≈…", 0xAB)),
    **dict(enumerate("∏√⋅", 0xD5)),
    0xE5: "∑",
    0xF2: "∫",
}
WORD_SCRIPTS = {
    "superscript": ("^", str.maketrans("0123456789+-−=()", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾")),
    "subscript": ("_", str.maketrans("0123456789+-−=()", "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎")),
}


def word_symbol(node):
    code = node.get(tag("w:char"), "")
    if node.get(tag("w:font"), "").lower() == "symbol" and re.fullmatch("(?:[fF]0|00)[0-9a-fA-F]{2}", code):
        return WORD_SYMBOLS.get(int(code, 16) & 0xFF)
    return None


def word_script(value, alignment):
    if alignment is None or not value.strip():
        return value
    marker, mapping = WORD_SCRIPTS[alignment]
    if all(ord(c) in mapping or c.isspace() for c in value):
        return value.translate(mapping)
    # Match the Office Math notation when Unicode lacks a script form.
    # Keep surrounding whitespace outside the group and quote delimiters.
    core = value.strip()
    escaped = core.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
    return value.replace(core, marker + "{" + escaped + "}", 1)


def paragraphs(doc, root, part, prefix, *, references=None, notes=None, only_parent=None, **extra):
    paragraph, text, run = (tag(prefix + ":" + key) for key in ("p", "t", "r"))
    controls = {tag(prefix + ":br"): "\n", tag(prefix + ":tab"): "\t"}
    if prefix == "w":
        # Match python-docx plain text. Keep a visible hyphen and a separator
        # for a positioned tab without guessing its width or leader pattern.
        controls.update({tag("w:noBreakHyphen"): "-", tag("w:ptab"): "\t", tag("w:cr"): "\n"})
    removed = removed_word_content(root) if prefix == "w" else set()
    positions = table_positions(root, prefix)
    cell_tag = tag(prefix + ":tc")
    for i, p in enumerate(root.iter(paragraph), 1):
        if only_parent is not None and p.getparent() is not only_parent:
            continue
        # Count all paragraphs for source locations, including text boxes
        # and nested tables inside removed rows.
        if removed and any(parent in removed for parent in p.iterancestors()):
            continue
        location = f"{part}#{prefix}:p[{i}]"
        context = {}
        if notes is not None:
            # Count all paragraphs for part-wide evidence, including separators,
            # but emit only ordinary notes referenced from the document body.
            note = next((a for a in p.iterancestors() if a in notes), None)
            if note is None:
                continue
            context = notes[note]
        pieces = []
        math = unsupported = missing_symbol = False
        scripts = {}
        walker = etree.iterwalk(p, events=("start",))
        for _, node in walker:
            # Word text boxes can nest a paragraph inside another paragraph.
            # The outer iterator already emits each inner paragraph separately.
            if (node is not p and node.tag == paragraph) or node in removed:
                walker.skip_subtree()
            elif prefix == "w" and node.tag == tag("m:oMath"):
                walker.skip_subtree()
                value = math_text(node, removed)
                if value is None:
                    unsupported = True
                    value = "[unsupported equation]"
                if value:
                    math = True
                    previous = node.getprevious()
                    if previous is not None and previous.tag == node.tag:
                        pieces.append("\n" if node.getparent().tag == tag("m:oMathPara") else " ")
                    pieces.append(value)
            elif prefix == "w" and node.tag == run:
                # Read only direct properties once per run. Earlier properties
                # under w:rPrChange and paragraph defaults do not apply here.
                align = node.findall("w:rPr/w:vertAlign", NS)
                if align:
                    mode = align[0].get(tag("w:val"))
                    require(len(align) == 1 and mode in (*WORD_SCRIPTS, "baseline"), "invalid Word alignment")
                    if mode != "baseline":
                        scripts[node] = mode
            elif node.tag == text:
                pieces.append(word_script(node.text or "", scripts.get(node.getparent())))
            elif prefix == "w" and node.tag == tag("w:sym") and node.getparent().tag == run:
                symbol = word_symbol(node)
                if symbol is None:
                    missing_symbol = True
                    symbol = "[unsupported symbol]"
                pieces.append(word_script(symbol, scripts.get(node.getparent())))
            elif references is not None and node.tag in NOTE_REFS and node.getparent().tag == run:
                key = (NOTE_REFS[node.tag], note_id(node))
                references.setdefault(key, location)
                require(len(references) <= MAX_ITEMS, "too many Word notes")
            # Word also uses w:tab in paragraph properties to define tab stops.
            elif node.tag in controls and (prefix != "w" or node.getparent().tag == run):
                pieces.append(controls[node.tag])
        cell = next(p.iterancestors(cell_tag), None) if positions else None
        position = positions.get(cell, {})
        value = "".join(pieces)
        if position.get("merge_continuation") and value.strip():
            doc.result["issues"].append(f"{location} stored text in a merged continuation cell")
        reason = "Text runs in XML order"
        if math:
            reason = "Text runs with Office Math in plain text"
        if unsupported:
            doc.result["issues"].append(f"{location} unsupported Office Math layout")
            reason = "Text runs with an omitted equation"
        if missing_symbol:
            doc.result["issues"].append(f"{location} unsupported Word symbol")
            reason += ", including an unsupported symbol"
        doc.block(
            value,
            evidence(location, "paragraph", 35 if unsupported or missing_symbol else 85, reason),
            **context,
            **extra,
            **position,
        )


def word_notes(doc, package, main, references):
    if not references:
        return
    kinds = {kind + "s" for kind, _ in references}
    parts = {}
    for kind, path in package.relationships(main, kinds).values():
        require(kind not in parts, "multiple Word note parts of the same kind")
        parts[kind] = path
    before = len(doc.result["blocks"])
    for kind in ("footnote", "endnote"):
        if kind + "s" not in kinds:
            continue
        part = parts.get(kind + "s")
        require(part, "missing Word note relationship")
        root = package.xml(part, f"w:{kind}s")
        notes = {}
        seen = set()
        for node in root.iterchildren(tag("w:" + kind)):
            number = note_id(node)
            require(number not in seen, "duplicate Word note ID")
            seen.add(number)
            location = references.get((kind, number))
            if location and node.get(tag("w:type"), "normal") == "normal":
                notes[node] = {"note": kind, "note_id": number, "reference": location}
        paragraphs(doc, root, part, "w", notes=notes)
    emitted = {(b["note"], b["note_id"]) for b in doc.result["blocks"][before:]}
    for kind, number in references:
        if (kind, number) not in emitted:
            doc.result["issues"].append(f"{kind} {number} has no extractable text")


def spreadsheet_text(value):
    # ST_Xstring escapes represent UTF-16 code units. Decode once so the
    # literal "_x005F_x000D_" becomes "_x000D_" rather than a carriage return.
    if "_x" not in value:
        return value
    text = re.sub(
        r"_x005[Ff]_(x[0-9A-Fa-f]{4}_)|_x([0-9A-Fa-f]{4})_",
        lambda m: "_" + m[1] if m[1] else chr(int(m[2], 16)),
        value,
    )
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le")


def rich_string(node):
    return "".join(spreadsheet_text(t.text or "") for t in node.xpath("x:t | x:r/x:t", namespaces=NS))


def cell_position(ref):
    match = re.fullmatch("([A-Z]{1,3})([1-9][0-9]{0,6})", ref)
    require(match and int(match[2]) <= 1048576, "malformed cell address")
    column = 0
    for char in match[1]:
        column = column * 26 + ord(char) - 64
    require(column <= 16384, "column outside worksheet")
    return int(match[2]), column


def worksheet_cells(root):
    """Missing references advance one row or cell, even across empty entries."""
    number = 0
    for row in root.iterfind("x:sheetData/x:row", NS):
        declared = row.get("r")
        if declared is None:
            number += 1
        else:
            require(re.fullmatch("[0-9]{1,7}", declared), "malformed row number")
            number = int(declared)
        require(1 <= number <= 1048576, "row outside worksheet")
        column = 0
        for cell in row.iterchildren(tag("x:c")):
            ref = cell.get("r")
            if ref is None:
                column += 1
                require(column <= 16384, "column outside worksheet")
                n, letters = column, ""
                while n:
                    n, rem = divmod(n - 1, 26)
                    letters = chr(65 + rem) + letters
                ref = letters + str(number)
            else:
                _, column = cell_position(ref)
            yield cell, ref


def range_cells(refs, blocks, kind):
    # Visit only range boundaries and stored values. A single merge can cover
    # the entire sheet, so never enumerate the rows or cells inside a range.
    end, start, cell = range(3)
    events = []
    for i, ref in enumerate(refs):
        require(i < MAX_ITEMS, f"too many {kind} ranges")
        first, separator, last = ref.partition(":")
        top, left = cell_position(first)
        bottom, right = cell_position(last) if separator else (top, left)
        require(top <= bottom and left <= right, f"reversed {kind} range")
        if kind != "merged" or top != bottom or left != right:
            events.append((top, start, left, right, ref))
            events.append((bottom + 1, end, left, right, ref))
    if not events:
        return
    for i, block in enumerate(blocks):
        row, column = cell_position(block["cell"])
        events.append((row, cell, column, column, i))

    # Active ranges are disjoint. A 16,384-bit index marks their first
    # columns. The rightmost start at or before "right" is the only possible
    # match for a cell, and detects any overlap when a new range opens.
    starts = 0
    active = {}
    for _, action, left, right, item in sorted(events):
        if action == end:
            starts ^= 1 << (left - 1)
            del active[left]
            continue
        previous = (starts & ((1 << right) - 1)).bit_length()
        overlaps = previous and active[previous][0] >= left
        if action == start:
            require(not overlaps, f"overlapping {kind} ranges")
            active[left] = right, item
            starts |= 1 << (left - 1)
        elif overlaps:
            yield blocks[item], active[previous][1]


def merged_cells(root, blocks, issues):
    refs = (node.get("ref", "") for node in root.iterfind("x:mergeCells/x:mergeCell", NS))
    for block, ref in range_cells(refs, blocks, "merged"):
        block["merged_range"] = ref
        if block["cell"] != ref.partition(":")[0]:
            issues.append(f"{block['location']} stored value outside the merged range's top-left cell")


FORMULA_REASON = "Cached formula result may be stale"


def worksheet(doc, root, part, strings, name):
    addresses = set()
    arrays = []
    first_block = len(doc.result["blocks"])
    require(root.find("x:sheetData", NS) is not None, "missing worksheet data")
    for cell, ref in worksheet_cells(root):
        kind = cell.get("t", "n")
        require(ref not in addresses, "duplicate cell address")
        addresses.add(ref)
        value = cell.findtext("x:v", namespaces=NS)
        formula = cell.find("x:f", NS)
        cached = formula is not None
        if cached and formula.get("t") == "array":
            # Only the top-left cell carries the formula. Other cells can
            # contain placeholders even when they look like literal numbers.
            area = formula.get("ref", "")
            require(area.partition(":")[0] == ref, "invalid array formula anchor")
            require(len(arrays) < MAX_ITEMS, "too many array formula ranges")
            arrays.append(area)
        location = f"{part}#{ref}"
        if cached and not value:
            doc.result["issues"].append(f"{location} missing formula cache")
            continue
        if kind == "inlineStr":
            inline = cell.find("x:is", NS)
            if inline is None:
                # openpyxl writes an empty string as a childless inlineStr cell.
                # Its address is already reserved, even for an implicit column.
                blank = len(cell) == 0 and not (cell.text or "").strip(" \t\r\n")
                require(blank, "missing inline string")
                continue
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
        elif kind == "str":
            value = spreadsheet_text(value or "")
        else:
            require(kind in ("n", "d"), "unsupported cell type")
        reason = FORMULA_REASON if cached else "Stored cell value without display formatting"
        doc.block(
            value or "",
            evidence(location, "cell", 55 if cached else 85, reason),
            sheet=name,
            cell=ref,
            strip=False,
        )
    if arrays:
        for block, _ in range_cells(arrays, doc.result["blocks"][first_block:], "array formula"):
            block.update(confidence=55, reason=FORMULA_REASON)
    if root.find("x:mergeCells", NS) is not None:
        merged_cells(root, doc.result["blocks"][first_block:], doc.result["issues"])


CHART_FIELDS = ("tx", "cat", "val", "xVal", "yVal", "bubbleSize")


def chart_points(doc, points, source, context, level=None):
    """Point indices are unique within a field or one category level."""
    used = set()
    complete = bool(points)
    if level is not None:
        context = {**context, "category_level": level}
    for point in points:
        raw = point.get("idx", "")
        require(re.fullmatch("[0-9]{1,10}", raw), "missing or malformed chart index")
        number = int(raw)
        require(number <= 4294967295 and number not in used, "invalid or duplicate chart index")
        used.add(number)
        value = point.findtext("c:v", namespaces=NS)
        if not value:
            complete = False
            continue
        cached = level is not None or point.getparent().tag in (tag("c:strCache"), tag("c:numCache"))
        reason = "Cached chart point may be stale" if cached else "Literal chart point"
        location = f"{source}/c:pt[@idx='{raw}']"
        doc.block(
            value,
            evidence(location, "chart", 55 if cached else 85, reason),
            strip=False,
            point=number,
            **context,
        )
    return complete


def chart_series(doc, root, part, slide, chart):
    # The series can reference an embedded workbook or an external source.
    # Read only literals and caches in this part. Never resolve a formula.
    series = root.iterfind("c:chart/c:plotArea/*/c:ser", NS)
    before = len(doc.result["blocks"])
    missing = False
    for index, item in enumerate(series, 1):
        for field in CHART_FIELDS:
            node = item.find("c:" + field, NS)
            if node is None:
                continue
            source = f"{part}#c:ser[{index}]/c:{field}"
            context = {"slide": slide, "chart": chart, "series": index, "field": field}
            label = node.find("c:v", NS)
            if field == "tx" and label is not None:
                doc.block(label.text or "", evidence(source, "chart", 85, "Series label"), **context)
                continue
            grouped = node.findall("c:multiLvlStrRef", NS) if field == "cat" else []
            if grouped:
                require(
                    len(grouped) == 1 and not node.xpath(
                        "c:strRef | c:numRef | c:strLit | c:numLit", namespaces=NS
                    ),
                    "ambiguous chart category data",
                )
                caches = grouped[0].findall("c:multiLvlStrCache", NS)
                require(len(caches) <= 1, "multiple chart category caches")
                levels = grouped[0].findall("c:multiLvlStrCache/c:lvl", NS)
                if not levels:
                    missing = True
                # Leaf labels come first. A parent point marks the first
                # category in its group. Never expand sparse indexes or ptCount.
                for level, group in enumerate(levels, 1):
                    path = f"{source}/c:multiLvlStrRef/c:multiLvlStrCache/c:lvl[{level}]"
                    points = group.findall("c:pt", NS)
                    if not chart_points(doc, points, path, context, level):
                        missing = True
                continue
            points = node.xpath(
                "c:strRef/c:strCache/c:pt | c:numRef/c:numCache/c:pt | c:strLit/c:pt | c:numLit/c:pt",
                namespaces=NS,
            )
            if not chart_points(doc, points, source, context):
                missing = True
    if missing or len(doc.result["blocks"]) == before:
        doc.result["issues"].append(f"slide {slide} chart {chart} has missing or unsupported series data")


def speaker_text(doc, package, rels, slide, seen):
    paths = [path for kind, path in rels.values() if kind == "notesSlide"]
    if not paths:
        return
    require(len(paths) == 1 and paths[0] not in seen, "ambiguous or repeated speaker notes")
    part = paths[0]
    seen.add(part)
    root = package.xml(part, "p:notes")
    # A notes page may also contain a slide thumbnail, footer, number,
    # dates and unrelated text boxes. Only read the notes body placeholder.
    shapes = root.xpath("p:cSld/p:spTree/p:sp[p:nvSpPr/p:nvPr/p:ph[@type='body']]", namespaces=NS)
    require(len(shapes) <= 1, "ambiguous speaker notes placeholder")
    if shapes:
        bodies = shapes[0].findall("p:txBody", NS)
        require(len(bodies) <= 1, "ambiguous speaker notes text")
        if bodies:
            paragraphs(doc, root, part, "a", only_parent=bodies[0], slide=slide, note="speaker")


def slide_text(doc, package, part, slide, note_parts):
    root = package.xml(part, "p:sld")
    paragraphs(doc, root, part, "a", slide=slide)
    charts = root.findall(".//c:chart", NS)
    if not charts and note_parts is None:
        return
    package.charts += len(charts)
    require(package.charts <= 256, "too many charts")
    kinds = {"chart"} if charts else set()
    if note_parts is not None:
        kinds.add("notesSlide")
    rels = package.relationships(part, kinds, optional=not charts)
    for chart, node in enumerate(charts, 1):
        key = node.get(tag("r:id"))
        require(key in rels and rels[key][0] == "chart", "missing chart relationship")
        _, path = rels[key]
        content = package.xml(path, "c:chartSpace")
        paragraphs(doc, content, path, "a", slide=slide, chart=chart)
        chart_series(doc, content, path, slide, chart)
    if note_parts is not None:
        speaker_text(doc, package, rels, slide, note_parts)


def ordered_parts(doc, package, main, slides, *, speaker_notes=False):
    root = package.xml(main, "p:presentation" if slides else "x:workbook")
    kinds = {"slide"} if slides else {"worksheet", "chartsheet"}
    rels = package.relationships(main, kinds | {"sharedStrings"})
    strings = []
    if not slides:
        shared = [path for rel, path in rels.values() if rel == "sharedStrings"]
        require(len(shared) <= 1, "multiple string tables")
        if shared:
            strings = [rich_string(si) for si in package.xml(shared[0], "x:sst").findall("x:si", NS)]
    items = root.findall("p:sldIdLst/p:sldId" if slides else "x:sheets/x:sheet", NS)
    require(0 < len(items) <= 256, "missing or excessive slides or sheets")
    seen = set()
    note_parts = set() if speaker_notes else None
    for i, item in enumerate(items, 1):
        source, part = rels.get(item.get(tag("r:id")), (None, None))
        require(source in kinds and part not in seen, "missing or duplicate slide or sheet")
        seen.add(part)
        if slides:
            slide_text(doc, package, part, i, note_parts)
        else:
            require(item.get("name"), "missing sheet name")
            if source == "chartsheet":
                # Validate the part. Standalone chart sheets have no cell grid.
                package.xml(part, "x:chartsheet")
            else:
                worksheet(doc, package.xml(part, "x:worksheet"), part, strings, item.get("name"))


def read(kind, data, *, speaker_notes=False, ocr=False):
    require(not ocr or kind == "pdf", "--ocr requires a PDF file")
    require(not speaker_notes or kind == "pptx", "--speaker-notes requires a PPTX file")
    if kind == "pdf":
        return pdf(data, ocr=ocr)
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
            references = {}
            paragraphs(doc, body, main, "w", references=references)
            word_notes(doc, package, main, references)
        else:
            ordered_parts(doc, package, main, kind == "pptx", speaker_notes=speaker_notes)
    return doc.finish()
