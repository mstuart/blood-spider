"""Limits, safe parser settings and the common evidence format."""

from lxml import etree

MIB = 1024 * 1024
MAX_ITEMS = 10_000


class Invalid(ValueError):
    """A safe diagnostic that can be shown without echoing document contents."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def parse(data, xml=False):
    text = data.decode("utf-8-sig")
    require("\0" not in text, "NUL in input")
    if xml:
        require("<!DOCTYPE" not in text, "DTDs are forbidden")
        parser = etree.XMLParser(
            encoding="utf-8", no_network=True, load_dtd=False, resolve_entities=False, decompress=False
        )
    else:
        parser = etree.HTMLParser(encoding="utf-8", no_network=True, decompress=False)
    root = etree.fromstring(data, parser)
    # libxml2 can return a partial HTML tree after hitting its depth limit.
    require(not parser.error_log.filter_from_fatals(), "parser stopped before the end of the document")
    require(root is not None, "empty document")
    for index, _ in enumerate(root.iter()):
        require(index < 100_000, "too many nodes")
    return root


def evidence(location, via, confidence, reason):
    return {"location": location, "via": via, "confidence": confidence, "reason": reason}


class Document:
    def __init__(self, kind):
        self.result = {"format": kind, "metadata": {}, "evidence": {}, "blocks": [], "issues": []}
        self.size = 0

    def field(self, name, value, source):
        if value and name not in self.result["metadata"]:
            self.result["metadata"][name] = value
            self.result["evidence"][name] = source

    def block(self, text, source, *, strip=True, **extra):
        if strip:
            text = text.strip()
        if not text:
            return
        self.size += len(text.encode())
        require(self.size <= 2 * MIB and len(self.result["blocks"]) < MAX_ITEMS, "too much extracted text")
        self.result["blocks"].append({"text": text, **source, **extra})

    def finish(self):
        blocks = self.result["blocks"]
        self.result["text"] = "\n\n".join(block["text"] for block in blocks)
        return self.result, int(not blocks or bool(self.result["issues"]))
