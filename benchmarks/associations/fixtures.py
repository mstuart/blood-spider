"""Generated ticket prices. Build the answer key from the source records before reading HTML."""

from collections import defaultdict
from itertools import product
import xml.etree.ElementTree as ET


ROUTES = ("harbor", "central", "airport")
GROUPS = ("Adult", "Child")
LABELS = ("Fare", "Tax")
COLUMNS = tuple(product(GROUPS, LABELS))
KEY = {"name": "route", "css": ":scope", "attr": "data-key"}
SCHEMAS = {
    "table": dict(rows="tbody tr", key="route", fields=[KEY] + [
        dict(name=f"{group}_{label}".lower(), type="integer",
             **({"css": f"td:nth-child({i + 1})"} if i % 2 else {"xpath": f"./td[{i}]"}))
        for i, (group, label) in enumerate(COLUMNS, 1)
    ]),
    "aria": dict(rows="section", key="route", fields=[
        KEY, dict(name="amount", css="b.amount", witness="[aria-labelledby]", type="integer")
    ]),
}


def price(route, column, revision):
    return 1000 + 400 * ROUTES.index(route) + 60 * column + revision


def table(revision=0, order=COLUMNS, prefix="", change=""):
    group_heads = []
    for group in (order[0][0], order[2][0]):
        name = {"Adult": "Senior", "Child": "Infant"}[group] if change == "renamed" else group
        group_heads.append(f'<th scope="colgroup" colspan="2" id="{prefix}g{group}">{name}</th>')
    heads = []
    for group, label in order:
        index = COLUMNS.index((group, label))
        source = f'{prefix}c{index}'
        if change == "one-missing" and index == 0:
            source = "unused"
        if change == "duplicate-id":
            source = f'{prefix}c{index // 2 * 2}'
        heads.append(f'<th scope="col" id="{source}">{label}</th>')

    rows = []
    for route in reversed(ROUTES) if revision else ROUTES:
        cells = []
        for group, label in order:
            index = COLUMNS.index((group, label))
            leaf = index // 2 * 2 if change == "ambiguous" else index
            refs = f"r{route} {prefix}g{group} {prefix}c{leaf}"
            attr = "" if change == "removed" else f' headers="{refs}"'
            cells.append(f'<td{attr}>{price(route, index, revision)}</td>')
        rows.append(f'<tr data-key="{route}"><th scope="row" id="r{route}">{route}</th>{"".join(cells)}</tr>')
    html = ('<table><thead><tr><th rowspan="2" scope="col">Route</th>' + "".join(group_heads)
            + '</tr><tr>' + "".join(heads) + '</tr></thead><tbody>' + "".join(rows) + '</tbody></table>')
    valid = {0, 1, 2, 3} if not change else ({1, 2, 3} if change == "one-missing" else set())
    expected = [price(route, i, revision) if i in valid else None for route in ROUTES for i in range(4)]
    return html, expected


def aria(revision=0, change=""):
    sections = []
    for route in reversed(ROUTES) if revision else ROUTES:
        prefix = "new" if change == "new-ids" else ""
        group, label = f"{prefix}g{route}", f"{prefix}l{route}"
        group_name = "Child" if change in ("reused-group", "reused-both") else "Adult"
        label_name = "Tax" if change in ("reused-label", "reused-both") else "Fare"
        ids = [group, label]
        if change == "repeated-token":
            ids = [group, group]
        if change == "reversed":
            ids.reverse()
        target = f'<span id="{label}">{label_name}</span>'
        if change == "removed":
            target = ""
        if change == "duplicate-id":
            target += f'<span id="{label}">Tax</span>'
        sections.append(f'<section data-key="{route}"><b class="amount" aria-labelledby="{" ".join(ids)}">'
                        f'{price(route, 0, revision)}</b><span id="{group}">{group_name}</span>{target}</section>')
    expected = [price(route, 0, revision) if change in ("", "new-ids") else None for route in ROUTES]
    return "<main>" + "".join(sections) + "</main>", expected


def fixtures():
    yield "table", "stable", table()
    yield "aria", "stable", aria()
    # A legal layout keeps the two columns of each group together.
    for prefix in ("", "v2"):
        for index, (flip, left, right) in enumerate(product((False, True), repeat=3)):
            order = []
            for group, reverse in zip(GROUPS[::-1] if flip else GROUPS, (left, right)):
                order.extend((group, label) for label in (LABELS[::-1] if reverse else LABELS))
            variant = "new-ids" if prefix else "same-ids"
            yield "table", f"{variant}-{index}", table(1 + index + 8 * bool(prefix), order, prefix)
    for index, fault in enumerate(("renamed", "one-missing", "duplicate-id", "ambiguous", "removed"), 17):
        yield "table", fault, table(index, change=fault)
    for index, fault in enumerate(("", "new-ids", "reused-group", "reused-label", "reused-both",
                                   "removed", "duplicate-id", "repeated-token", "reversed"), 1):
        yield "aria", fault or "new-value", aria(index, fault)


def keyed(kind, html):
    """Fixture-specific structured reader using ElementTree and exact visible names."""
    root = ET.fromstring(html)
    by_id = defaultdict(list)
    for source in root.findall(".//*[@id]"):
        by_id[source.get("id")].append(source)
    rows = {}
    for row in root.findall("./tbody/tr" if kind == "table" else "./section"):
        matches = defaultdict(list)
        for cell in row.findall("./td" if kind == "table" else "./b"):
            attr = "headers" if kind == "table" else "aria-labelledby"
            ids = cell.get(attr, "").split()
            if any(len(by_id[token]) != 1 for token in ids):
                continue
            sources = [by_id[token][0] for token in ids]
            if kind == "table":
                if len(sources) != 3 or sources[0] is not row.find("./th"):
                    continue
                if [source.get("scope") for source in sources] != ["row", "colgroup", "col"]:
                    continue
                sources = sources[1:]
            name = tuple(source.text for source in sources)
            matches[name].append(int(cell.text))
        rows[row.get("data-key")] = matches
    fields = COLUMNS if kind == "table" else COLUMNS[:1]
    return [rows[route][field][0] if len(rows[route][field]) == 1 else None
            for route in ROUTES for field in fields]
