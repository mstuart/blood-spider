"""Read private L3S-GN1 pairs offline for research only. Never write corpus files."""

import codecs
import hashlib
import re
import tarfile
from pathlib import Path

from lxml import etree

PIN = "bf982d84a50eebdc16f15049af885643a87c31c7fa836e8086868893cdac7520"
COUNT = 621
ROOT = "raw/l3s-gn1/"
MAPPING = "url-mapping.txt"
FOLDERS = ("original", "annotated")
CHARSET = re.compile(rb"""<meta\b[^>]*?\bcharset\s*=\s*["']?([a-z0-9._-]+)""", re.I)
SKIP = {"head", "script", "style", "template"}
OTHER = {"x-nc-sel0", "x-nc-sel1", "x-nc-sel3", "x-nc-sel4", "x-nc-sel5"}


def decode(raw):
    """Apply the same byte-only rule independently to each file in a pair."""
    for bom, encoding in (
        (codecs.BOM_UTF32_LE, "utf-32"), (codecs.BOM_UTF32_BE, "utf-32"),
        (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16"),
        (codecs.BOM_UTF8, "utf-8-sig"),
    ):
        if raw.startswith(bom):
            return raw.decode(encoding, errors="replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    match = CHARSET.search(raw[:4096])
    if match:
        try:
            encoding = codecs.lookup(match[1].decode("ascii")).name
            if encoding.startswith(("iso8859-", "cp125")) and encoding != "iso8859-1":
                return raw.decode(encoding, errors="replace")
        except LookupError:
            pass
    return raw.decode("cp1252", errors="replace")


def fulltext(node, selected=False):
    """Traverse text once, keeping a child's tail in its parent's selection."""
    if not isinstance(node.tag, str) or node.tag in SKIP:
        return
    classes = set(node.get("class", "").split())
    if "x-nc-invisible" in classes or classes & OTHER:
        return
    selected = selected or (node.tag == "span" and "x-nc-sel2" in classes)
    if selected and node.text:
        yield node.text
    for child in node:
        yield from fulltext(child, selected)
        if selected and child.tail:
            yield child.tail


def reference(raw):
    # Force UTF-8 so a stale charset declaration cannot reinterpret the decoded text.
    parser = etree.HTMLParser(encoding="utf-8", no_network=True)
    tree = etree.HTML(decode(raw).encode(), parser)
    if tree is None:
        return ""
    return " ".join(" ".join(fulltext(tree)).split())


def inventory(path):
    files = {}
    with Path(path).open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != PIN:
            raise ValueError("wrong L3S-GN1 archive digest")
        source.seek(0)
        with tarfile.open(fileobj=source, mode="r|xz") as archive:
            for member in archive:
                if member.isdir() or not member.name.startswith(ROOT):
                    continue
                name = member.name[len(ROOT):]
                if name != MAPPING and name.partition("/")[0] not in FOLDERS:
                    continue
                if not member.isfile() or name in files:
                    raise ValueError("invalid L3S-GN1 member")
                files[name] = archive.extractfile(member).read()
    return files


def pairs(files):
    """Require a one-to-one join to both directories before releasing any pair."""
    if MAPPING not in files:
        raise ValueError("missing L3S-GN1 mapping")
    order = {}
    for line in files.pop(MAPPING).decode().splitlines():
        match = re.fullmatch(r"<urn:uuid:([a-fA-F0-9-]+)>\t([^\t]+)", line)
        if not match or match[1] in order:
            raise ValueError("invalid L3S-GN1 mapping")
        order[match[1]] = match[2]
    expected = {f"{folder}/{uid}.html" for uid in order for folder in FOLDERS}
    if len(order) != COUNT or expected != files.keys():
        raise ValueError("incomplete L3S-GN1 inventory")
    for index, (uid, url) in enumerate(order.items()):
        key = hashlib.sha256(f"l3s-gn1/{index}".encode()).hexdigest()
        raw = files.pop(f"original/{uid}.html")
        annotated = files.pop(f"annotated/{uid}.html")
        yield key, url, raw, decode(raw), reference(annotated)


def pages(source_path):
    """Yield private key, URL, original bytes, reader input and reference in mapping order."""
    try:
        yield from pairs(inventory(source_path))
    except (OSError, EOFError, tarfile.TarError, UnicodeError, etree.LxmlError):
        raise ValueError("could not read L3S-GN1 source") from None
