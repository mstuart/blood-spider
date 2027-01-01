"""Check Schema.org Offer currency when the product, price and witness stay the same."""

import argparse
from collections import Counter
from functools import partial
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from price_context import SCHEMA, run


def offer(code="USD", amount=29, wrapped=False):
    price = f'<b class="price" itemprop="price">{amount}.00</b>'
    if wrapped:
        price = f"<div>{price}</div>"
    return (
        '<article data-sku="A" itemscope itemtype="https://schema.org/Offer">'
        f'{price}'
        f'<meta itemprop="priceCurrency" content="{code}">'
        '<span class="stock">8</span></article>'
    )


def check(args, folder, wrapped):
    page = partial(offer, wrapped=wrapped)
    before = args.before or (wrapped and args.before_wrapped)
    path, schema = folder / "page.html", folder / "schema.json"
    schema.write_text(json.dumps(SCHEMA))
    first, last, memory = (folder / f"{name}.json" for name in ("first", "last", "memory"))
    writer = args.writer or args.binary
    for snapshot, amount in ((first, 27), (last, 29)):
        path.write_text(page(amount=amount))
        assert run(writer, "record", path, "--schema", schema, "--output", snapshot).returncode == 0
    assert run(writer, "learn", first, last, "--approve", "--output", memory).returncode == 0

    unchanged = [(page(), 29), (page(amount=31), 31), (page(" usd "), 29)]
    changed = [
        page("JPY"), page("US"), page(""),
        page().replace("priceCurrency", "currency"),
        page().replace("<meta", '<meta itemprop="priceCurrency" content="EUR"><meta'),
        page().replace("<meta", "<meta hidden"),
    ]
    if wrapped:
        metadata = page().replace("<meta", "<div><meta").replace("<span", "</div><span")
        unchanged.append((metadata, 29))
        changed.extend([
            metadata.replace("USD", "JPY"),
            metadata.replace("<div><meta", "<div hidden><meta"),
            metadata.replace("<div><meta", "<div itemscope><meta"),
            page().replace("itemscope", "itemscope itemref=elsewhere"),
        ])
    totals = Counter()
    for flag, saved in (("--baseline", last), ("--memory", memory)):
        original = saved.read_bytes()
        for moved in (False, True):
            markup = [html for html, _ in unchanged] + changed
            if moved:
                markup = [html.replace('class="price"', 'class="new"') for html in markup]
            data = "".join(json.dumps(html) + "\n" for html in markup)
            result = run(args.binary, "batch", "extract", flag, saved, "--recover-at", "75", data=data)
            lines = result.stdout.splitlines()
            assert len(lines) == len(markup)
            for i, line in enumerate(lines):
                reply = json.loads(line)
                (row,) = reply["rows"]
                publish = i < len(unchanged) or before
                expected = ("recovered" if moved else "ok") if publish else "drift"
                price = unchanged[i][1] if i < len(unchanged) else 29
                assert row["status"]["price"] == expected, (flag, moved, i, row)
                assert reply["ok"] == row["ok"] == publish
                assert row["data"] == dict(sku="A", stock=8, price=price if publish else None)
                totals[expected] += 1
            assert result.returncode == int(not before)
        path.write_text(page("JPY"))
        result = run(args.binary, "extract", path, flag, saved)
        (row,) = json.loads(result.stdout)
        finding = row["checks"][1]
        assert result.returncode == int(not before)
        if before:
            assert finding["confidence"] == 100 and row["data"]["price"] == 29, row
        else:
            assert finding["status"] == "drift" and "price currency" in finding["detail"], row
            assert row["data"] == dict(sku="A", stock=8, price=None) and not finding["value"], row
        assert saved.read_bytes() == original
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--writer", type=Path, help="Record the trusted examples with an earlier CLI")
    parser.add_argument("--before", action="store_true", help="Check 0.40 behavior on the same pages")
    parser.add_argument("--before-wrapped", action="store_true", help="Check the earlier direct-child-only behavior")
    args = parser.parse_args()
    args.binary = args.binary.resolve(strict=True)
    if args.writer:
        args.writer = args.writer.resolve(strict=True)
    with TemporaryDirectory() as tmp:
        counts = check(args, Path(tmp), False) + check(args, Path(tmp), True)
    print(f"Checked {sum(counts.values())} batch Offer prices and 4 direct checks: {dict(counts)}")
