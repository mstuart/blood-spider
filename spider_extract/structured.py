"""Structured records, native discovery and checked schema suggestions."""

import csv
import json
import re
import subprocess
from decimal import Decimal
from io import StringIO
from pathlib import Path

from .common import MAX_ITEMS, MIB, evidence, require


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def read_csv(text):
    rows = csv.reader(StringIO(text, newline=""), strict=True)
    header = next(rows, [])
    require(
        header and all(k.strip() for k in header) and len(header) == len(set(header)),
        "empty or duplicate CSV header",
    )
    for i, row in enumerate(rows, 2):
        require(len(header) == len(row), "ragged CSV row")
        yield f"row[{i}]", dict(zip(header, row))


def decimal_number(token):
    value = float(token)
    # Account for JSON's decimal representation when testing the round trip.
    require(Decimal(str(value)) == Decimal(token), "JSON number would lose precision")
    return value


def read_json(text, lines):
    if lines:
        for i, line in enumerate(text.split("\n"), 1):
            if line.strip():
                yield f"line[{i}]", json.loads(line, object_pairs_hook=unique, parse_float=decimal_number)
    else:
        data = json.loads(text, object_pairs_hook=unique, parse_float=decimal_number)
        if isinstance(data, list):
            for i, item in enumerate(data):
                yield f"/{i}", item
        else:
            yield "", data


def records(kind, text):
    rows = read_csv(text) if kind == "csv" else read_json(text, kind == "jsonl")
    items = []
    fields = 0
    for location, value in rows:
        require(isinstance(value, dict), "expected a record object")
        fields += len(value)
        require(fields <= 40_000 and len(items) < MAX_ITEMS, "too many records or fields")
        sources = {}
        for n, key in enumerate(value, 1):
            token = key.replace("~", "~0").replace("/", "~1")
            path = f"{location}/column[{n}]" if kind == "csv" else f"{location}/{token}"
            sources[key] = evidence(path, kind, 95, "Explicit field in a parsed record")
        items.append({"location": location, "value": value, "evidence": sources})
    return {"format": kind, "items": items}, int(not items)


def confidence(source, via):
    if via == "ambiguous":
        return 0, "Multiple candidates disagree"
    if source in ("jsonld", "microdata", "opengraph") or via.startswith(("itemprop:", "data-")):
        return 90, "Publisher-supplied property"
    if source == "table":
        return 80, "Column mapped by header"
    if via in ("href", "src"):
        return 75, "Attribute on a candidate listing"
    return 55, "Inferred from layout or visible text"


def native(data, root, args):
    folder = Path(args["work"])
    path = folder / "saved.html"
    path.write_bytes(data)
    binary = Path(args["spider"]).resolve()

    def run(command, *flags):
        result = subprocess.run([binary, command, path, *flags], check=False, capture_output=True, timeout=4)
        require(
            result.returncode in (0, 1) and len(result.stdout) <= 8 * MIB,
            "native Spider failed or exceeded output limit",
        )
        if command == "extract" and result.returncode == 1:
            # Failed keys produce a review status without a JSON body.
            return [], 1
        return json.loads(result.stdout), result.returncode

    report, status = run("discover")
    if args["command"] == "suggest":
        schema = infer(root, report, run, folder)
        return schema, int(schema is None)
    report["jsonld"], _ = run("jsonld")
    for item in report["items"]:
        for source in item["evidence"]:
            score, reason = confidence(item["source"], source["via"])
            source.update(confidence=score, reason=reason)
    issues = report["issues"] or report["jsonld"]["issues"]
    return report, int(bool(issues) or (status and not report["jsonld"]["items"]))


def identifier(name):
    return bool(re.fullmatch("[A-Za-z_][A-Za-z0-9_-]{0,63}", name))


def selector(row, node):
    if row is node:
        return ":scope"
    if not identifier(node.tag):
        return None
    prop = node.get("itemprop", "")
    if identifier(prop):
        return f"[itemprop={prop}]"
    if node.tag in ("th", "td"):
        return f"{node.tag}:nth-child({1 + sum(isinstance(n.tag, str) for n in node.itersiblings(preceding=True))})"
    if node.tag == "a":
        return "a[href]"
    classes = node.get("class", "").split()
    if classes and identifier(classes[0]):
        return "." + classes[0]
    return node.tag


def infer(root, report, run, folder):
    """Only propose an unambiguous group with a repeatable unique identity."""
    items = [i for i in report["items"] if i["source"] in ("table", "repeated", "microdata")]
    if report["issues"] or len(items) < 2 or len({i["kind"] for i in items}) != 1:
        return None
    rows = []
    fields = None
    for item in items:
        matches = root.xpath(item["location"])
        if len(matches) != 1:
            return None
        row = matches[0]
        rows.append(row)
        if row.getparent() is None or row.getparent() is not rows[0].getparent() or row.tag != rows[0].tag:
            return None
        current = {}
        for source in item["evidence"]:
            name = source["field"]
            value = item[name]
            if not value:
                continue
            nodes = root.xpath(source["location"])
            if len(nodes) != 1:
                continue
            node = nodes[0]
            if node is not row and row not in node.iterancestors():
                continue
            css = selector(row, node)
            if not css:
                continue
            field = {"name": name, "css": css}
            for attr in ("data-" + name, "href", "src", "content", "datetime", "value"):
                if node.get(attr, "").strip() == value:
                    field["attr"] = attr
                    break
            current[name] = field
        if fields is None:
            fields = current
        else:
            fields = {k: v for k, v in fields.items() if current.get(k) == v}
    if not fields or "name" not in fields or len(fields) < 2:
        return None
    key = next(
        (k for k in ("sku", "url", "name") if k in fields and len({i[k] for i in items}) == len(items)), None
    )
    row = rows[0]
    parent = row.getparent().tag
    if not key or not identifier(row.tag) or not identifier(parent):
        return None
    schema = {"rows": f"{parent} > {row.tag}", "key": key, "fields": list(fields.values())}
    schema_path = folder / "schema.json"
    schema_path.write_text(json.dumps(schema), encoding="utf-8")
    observed, status = run("extract", "--schema", schema_path)
    expected = [{name: item[name] for name in fields} for item in items]
    if status or [record["data"] for record in observed] != expected:
        return None
    return schema
