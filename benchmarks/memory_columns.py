"""Check approved heading evidence across all 24 column permutations, offline."""

import argparse
from collections import Counter
from importlib.metadata import version
from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from columns import COLUMNS, FIELDS, KEYS, document

POSITIONS = range(len(FIELDS))
LOCATORS = [("css", f"td:nth-child({i})") if i % 2 else ("xpath", f"./td[{i}]")
            for i in range(1, 5)]
SCHEMA = dict(rows="tbody tr", key="id", fields=[
    dict(name="id", css=":scope", attr="data-key"),
    *(dict(name=name, type="integer", **{method: query})
      for name, (method, query) in zip(FIELDS, LOCATORS, strict=True)),
])
ORIGINAL = document(POSITIONS, 0)
ORDERS = list(permutations(POSITIONS))
PAGES = [document(order, shift) for shift, order in enumerate(ORDERS, 1)]


def headerless(shift):
    page = document(POSITIONS, shift)
    return "<table>" + page.split("</thead>")[1]


def learn(binary, folder):
    source, schema = folder / "page.html", folder / "schema.json"
    schema.write_text(json.dumps(SCHEMA))
    first, second, bare = (folder / name for name in ("first", "second", "bare"))
    for page, path in ((ORIGINAL, first), (headerless(100), second), (headerless(200), bare)):
        source.write_text(page)
        subprocess.run([binary, "record", source, "--schema", schema, "--output", path],
                       check=True, timeout=10, capture_output=True)
    for old, latest, name in ((first, second, "headed_first"), (second, first, "headed_last"),
                              (bare, second, "plain")):
        subprocess.run([binary, "learn", old, latest, "--approve", "--output", folder / name],
                       check=True, timeout=10, capture_output=True)


def score(counts, shift, key, index, value):
    expected = 1000 + shift + 50 * KEYS.index(key) + index * 5
    if value is not None and type(value) is not int:
        raise ValueError("expected integer or null")
    counts["withheld" if value is None else "correct" if value == expected else "wrong"] += 1


def evaluate(binary, memory, pages, flags, check=False):
    frames = "".join(json.dumps(page) + "\n" for page in pages)
    p = subprocess.run([binary, "batch", "extract", "--memory", memory, *flags], input=frames,
                       text=True, timeout=15, capture_output=True)
    if p.returncode not in (0, 1):
        raise RuntimeError(p.stderr)
    counts = Counter(correct=0, wrong=0, withheld=0)
    output = [json.loads(line) for line in p.stdout.splitlines()]
    if len(output) != len(pages) or p.returncode != int(any(not frame["ok"] for frame in output)):
        raise ValueError("incorrect batch count or status")
    for shift, frame in enumerate(output, 1):
        rows = frame["rows"]
        if [r["key"] for r in rows] != list(reversed(KEYS)) or frame["ok"] != all(r["ok"] for r in rows):
            raise ValueError("changed row order or inconsistent frame")
        for row in rows:
            data, status = row["data"], row["status"]
            if data["id"] != row["key"] or status["id"] != "ok" or row["ok"] != all(
                    data[field] is not None for field in FIELDS):
                raise ValueError("changed key or inconsistent row")
            for i, name in enumerate(FIELDS):
                moved = ORDERS[shift - 1][i] != i
                expected = "ok"
                if moved:
                    expected = "recovered" if flags == ["--recover-at", "75"] else "drift"
                allowed = {"drift"} if data[name] is None else {"ok", "recovered"}
                if status[name] not in allowed or (check and status[name] != expected):
                    raise ValueError(f"{memory.name} {flags} page {shift}, {row['key']}.{name} "
                                     f"has status {status[name]}, expected {expected}")
                score(counts, shift, row["key"], i, data[name])
    return counts


def compare(binary, folder, check=False):
    modes = {name: {} for name in ("headed_first", "headed_last")}
    for mode, flags in (("strict", []), ("recover_75", ["--recover-at", "75"]),
                        ("recover_76", ["--recover-at", "76"])):
        # With no heading evidence in either snapshot, ordinary matching still works.
        control = evaluate(binary, folder / "plain", [headerless(1)], flags, check=True)
        if control["correct"] != 12:
            raise ValueError("headerless control lost fields")
        for order, counts in modes.items():
            counts[mode] = evaluate(binary, folder / order, PAGES, flags, check)
    return modes


def peers(folder):
    from lxml import html
    from scrapling import Selector

    # Scrapling stores one example per identifier. Give it the headed page.
    url = "https://example.org/columns"
    opts = dict(url=url, adaptive=True, storage_args=dict(storage_file=str(folder / "local.db"), url=url))

    def adaptive(page, save):
        for row in Selector(page, **opts).css("tbody tr"):
            key = row.attrib["data-key"]
            for i, (method, query) in enumerate(LOCATORS):
                identifier = f"{key}-{i}"
                if not save and not row.retrieve(identifier):
                    raise ValueError("missing Scrapling example")
                matches = getattr(row, method)(query, identifier=identifier, auto_save=save, adaptive=not save)
                cell, = matches
                yield key, i, int(cell.text)

    if len(list(adaptive(ORIGINAL, True))) != 12:
        raise ValueError("missing baseline cells")
    original = html.fromstring(ORIGINAL).xpath("//thead/tr/th/text()")
    if original != list(COLUMNS):
        raise ValueError("unexpected headings")
    named, positional = Counter(), Counter()
    for shift, page in enumerate(PAGES, 1):
        for key, i, value in adaptive(page, False):
            score(positional, shift, key, i, value)
        # A custom lxml reader can follow a known, unique header instead of a position.
        doc = html.fromstring(page)
        columns = doc.xpath("//thead/tr/th/text()")
        if sorted(columns) != sorted(original):
            raise ValueError("ambiguous columns")
        for row in doc.xpath("//tbody/tr"):
            cells = row.xpath("./td/text()")
            for i, label in enumerate(original):
                score(named, shift, row.get("data-key"), i, int(cells[columns.index(label)]))
    if sum(named.values()) != 288 or sum(positional.values()) != 288:
        raise ValueError("wrong peer coverage")
    return {f"Scrapling {version('scrapling')} adaptive": positional,
            f"lxml {version('lxml')} custom header lookup": named}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader", type=Path)
    parser.add_argument("--previous", type=Path, help="write the memory files with this earlier reader and compare both")
    parser.add_argument("--peers", action="store_true", help="also run local Scrapling and lxml")
    parser.add_argument("--check", action="store_true", help="require correct statuses and values in both approval orders")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        learn((args.previous or args.reader).resolve(), folder)
        results = dict(current=compare(args.reader.resolve(), folder, args.check))
        if args.previous:
            results["previous"] = compare(args.previous.resolve(), folder)
        if args.peers:
            results.update(peers(folder))
    print(json.dumps(results, indent=2))
    if args.check:
        for modes in results["current"].values():
            for mode, counts in modes.items():
                withheld = 0 if mode == "recover_75" else 216
                if counts != dict(correct=288 - withheld, wrong=0, withheld=withheld):
                    raise SystemExit(f"review native table headings in memory ({mode})")


if __name__ == "__main__":
    main()
