"""Offline catalog challenge. Run python3 benchmarks/catalog_drift.py ./spider

Score variant, price and dispatch by SKU, even on rows needing review.
Each run has 96 desired values and 48 cases requiring abstention. A non-null
value is correct or wrong (including unexpected and duplicate emissions).
A withheld value is missed when desired, rejected otherwise. Use --details
to see wrong values. The two runs differ only in schema witness selectors.

These synthetic pages share a template, so counts cannot estimate real-world
error rates. Label-only changes test the limits of structural evidence. The
suite does not model JavaScript or visibility.
"""
import argparse
import json
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

# SKU, product, recorded offer, replacement offer. Dates are dispatch dates.
PRODUCTS = [
    ("P-12", "Day pack", ("Sand", 54.95, "2026-04-12"), ("Ochre", 49.95, "2026-04-19")),
    ("P-18", "Day pack", ("Sage", 68.00, "2026-04-13"), ("Moss", 62.50, "2026-04-21")),
    ("T-01", "Tent", ("Slate", 299.99, "2026-04-14"), ("Ink", 318.00, "2026-04-22")),
]
FIELDS = [
    dict(name="variant", css=".shade", witness="[data-role=color]"),
    dict(name="price", css=".price", witness="[itemprop=price]", type="number"),
    dict(name="dispatch", css=".ship", witness="[data-role=dispatch]", attr="datetime"),
]
OFFER = """<section class="offer">
  <p>Color <span class="shade" data-role="color">{0}</span></p>
  <p>Price <strong class="price" itemprop="price">{1:.2f}</strong></p>
  <p>Ships <time class="ship" data-role="dispatch" datetime="{2}">{2}</time></p>
</section>"""


def restyle(html, classes):
    for field, replacement in zip(FIELDS, classes):
        original = field["css"][1:]
        html = html.replace(f'class="{original}"', f'class="{replacement}"')
    return html


def cases(before, after):
    original = OFFER.format(*before)
    current = OFFER.format(*after)
    classes = ("swatch", "total", "leaves")
    renamed = restyle(current, classes)
    previous = (original.replace("Color ", "Previous color ").replace("Price ", "Was ")
                .replace("Ships ", "Last shipment "))
    decoy = (previous.replace('data-role="color"', 'data-role="archive"')
             .replace('itemprop="price"', 'data-role="list"')
             .replace('data-role="dispatch"', 'data-role="history"'))
    extras = restyle(decoy, ("old-tone", "msrp", "sent"))
    empty = (None, None, None)
    yield "recorded", original, before
    yield "reordered", original, before
    yield "new values", current, after
    yield "extra styles", restyle(current, ("shade tag", "price bold", "ship small")), after
    yield "new wrapper", current.replace("<p>", "<div><p>").replace("</p>", "</p></div>"), after
    yield "renamed", renamed, after
    yield "new tags", renamed.replace("span", "em").replace("strong", "b"), after
    yield "history first", extras + renamed, after
    yield "history last", renamed + extras, after
    yield "stale selectors", decoy + renamed, after
    yield "two offers", original + current, empty
    yield "two renamed offers", restyle(original, classes) + renamed, empty
    yield "no current offer", extras + "<p>Sold out</p>", empty
    yield "labels changed", previous, empty
    yield "price withdrawn", current.replace(f"{after[1]:.2f}", "Ask us"), (after[0], None, after[2])
    # Duplicate every identity with conflicting offers. No SKU has a unique answer.
    yield "duplicate keys", original, empty


def pages():
    catalog = {}
    for sku, title, before, after in PRODUCTS:
        for name, content, expected in cases(before, after):
            cards, answers = catalog.setdefault(name, ([], {}))
            head = f'<article data-sku="{sku}"><h2>{title}</h2>'
            cards.append(head + content + "</article>")
            if name == "duplicate keys":
                cards.append(head + OFFER.format(*after) + "</article>")
            for field, value in zip(FIELDS, expected):
                answers[sku, field["name"]] = value
    for name, (cards, answers) in catalog.items():
        if name != "recorded":
            cards.reverse()
        yield name, ("<main>" + "\n".join(cards) + "</main>", answers)


def score(rows, answers):
    counts = Counter()
    errors = []
    remaining = answers.copy()
    for row in rows:
        for field in FIELDS:
            name = field["name"]
            actual = row["data"][name]
            if actual is None:
                continue
            wanted = remaining.pop((row["key"], name), None)
            if actual == wanted and not isinstance(actual, bool):
                counts["correct"] += 1
            else:
                counts["wrong"] += 1
                errors.append(f"{row['key']} {name} emitted {actual!r}, expected {wanted!r}")
    for wanted in remaining.values():
        counts["rejected" if wanted is None else "missed"] += 1
    return counts, errors


def measure(binary, folder, witnessed, details):
    fields = [dict(f) for f in FIELDS]
    if not witnessed:
        for field in fields:
            del field["witness"]
    fields.insert(0, dict(name="sku", css=":scope", attr="data-sku"))
    schema = folder / "schema.json"
    schema.write_text(json.dumps(dict(rows="article", key="sku", fields=fields)))
    snapshot = folder / "record.json"
    page = folder / "catalog.html"
    total = Counter()
    print(binary, "with witnesses" if witnessed else "without witnesses")
    print(f'{"case":20} correct   wrong  missed rejected')
    for name, (html, answers) in pages():
        page.write_text(html, encoding="utf-8")
        if name == "recorded":
            subprocess.run([binary, "record", page, "--schema", schema, "--output", snapshot],
                           check=True, timeout=10)
        run = subprocess.run([binary, "extract", page, "--baseline", snapshot, "--recover-at", "75"],
                             capture_output=True, text=True, timeout=10)
        if run.returncode not in (0, 1):
            raise RuntimeError(f"{name}: {run.returncode} {run.stderr}")
        # A page-wide key failure can exit before writing JSON.
        if name == "duplicate keys" and run.returncode == 1 and not run.stdout.strip():
            rows = []
        else:
            rows = json.loads(run.stdout)
        counts, errors = score(rows, answers)
        total.update(counts)
        report(name, counts)
        if details:
            for error in errors:
                print("  ", error)
    report("total", total)


def report(name, counts):
    columns = ("correct", "wrong", "missed", "rejected")
    print(f"{name:20}" + "".join(f"{counts[k]:8}" for k in columns))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", nargs="+")
    parser.add_argument("--details", action="store_true", help="show wrong emissions")
    args = parser.parse_args()
    for path in args.binary:
        for witnessed in (False, True):
            with tempfile.TemporaryDirectory() as folder:
                measure(path, Path(folder), witnessed, args.details)
