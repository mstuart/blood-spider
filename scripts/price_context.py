"""Check prices with a stable SKU, selector, amount and witness on synthetic pages."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


SCHEMA = {
    "rows": "article", "key": "sku",
    "fields": [
        {"name": "sku", "css": ":scope", "attr": "data-sku"},
        {"name": "price", "css": ".price", "type": "number", "witness": "[itemprop=price]"},
        {"name": "stock", "css": ".stock", "type": "integer"},
    ],
}


def page(price=29, currency="USD", unit="L", variant="001", stock=8):
    return (
        f'<article data-sku="A" data-variant-id="{variant}" data-currency="CAD">'
        f'<div data-unit="{unit}"><b class="price" itemprop="price" data-currency="{currency}">'
        f'{price}.00</b></div><span class="stock">{stock}</span></article>'
    )


def run(binary, *args, data=None):
    result = subprocess.run([binary, *args], input=data, text=True, capture_output=True, timeout=10)
    assert result.returncode in (0, 1), (args, result.returncode, result.stderr)
    return result


def check(args, folder):
    path, schema = folder / "page.html", folder / "schema.json"
    schema.write_text(json.dumps(SCHEMA))
    first, saved, memory = [folder / f"{name}.json" for name in ("first", "latest", "memory")]
    writer = args.writer or args.binary
    for snapshot, price in ((first, 27), (saved, 29)):
        path.write_text(page(price, stock=5))
        assert run(writer, "record", path, "--schema", schema, "--output", snapshot).returncode == 0
    assert run(writer, "learn", first, saved, "--approve", "--output", memory).returncode == 0

    controls = [
        (page(), 29), (page(31), 31), (page(currency=" usd "), 29), (page(unit=" L "), 29),
        (page().replace("CAD", "EUR"), 29), (page().replace("<article", '<article data-sale-id="222"'), 29),
    ]
    drift = [
        page(currency="GBP"), page(unit="kg"), page(variant="002"),
        page(currency=""), page(unit=""), page(variant=""),
        page().replace('data-currency="USD"', ""), page().replace('data-unit="L"', ""),
        page().replace('data-variant-id="001"', ""), page(currency="US"), page(unit="3"),
        page().replace("<b ", '<b data-variant-id="1" '),
    ]
    pages = [markup for markup, _ in controls] + drift
    totals = Counter()
    for flag, source in (("--baseline", saved), ("--memory", memory)):
        original = source.read_bytes()
        for recover in (False, True):
            flags = [flag, source] + (["--recover-at", "75"] if recover else [])
            for moved in (False, True):
                frames = "".join(json.dumps(p.replace('class="price"', 'class="new"') if moved else p) + "\n"
                                 for p in pages)
                output = run(args.binary, "batch", "extract", *flags, data=frames)
                assert output.returncode == int(not args.before or (moved and not recover))
                lines = output.stdout.splitlines()
                assert len(lines) == len(pages)
                for i, line in enumerate(lines):
                    reply = json.loads(line)
                    (row,) = reply["rows"]
                    status = "ok"
                    if i >= len(controls) and not args.before:
                        status = "drift"
                    elif moved:
                        status = "recovered" if recover else "candidate"
                    published = status in ("ok", "recovered")
                    assert reply["ok"] == row["ok"] == published, (flags, moved, i, row)
                    assert row["status"]["price"] == status, (flags, moved, i, row)
                    value = controls[i][1] if i < len(controls) else 29
                    assert row["data"] == dict(sku="A", price=value if published else None, stock=8), row
                    totals[status] += 1

            for changed, detail in zip(drift[:3], ("currency", "unit", "variant")):
                path.write_text(changed)
                result = run(args.binary, "extract", path, *flags)
                (row,) = json.loads(result.stdout)
                finding = row["checks"][1]
                assert result.returncode == int(not args.before)
                if args.before:
                    assert finding["confidence"] == 100 and row["data"]["price"] == 29, row
                else:
                    assert finding["status"] == "drift" and detail in finding["detail"], row
                    assert row["data"]["price"] is None and not finding["value"], row
        assert source.read_bytes() == original
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--writer", type=Path, help="Create snapshots and memory using a previous CLI")
    parser.add_argument("--before", action="store_true", help="Verify the previously accepted changes")
    args = parser.parse_args()
    args.binary = args.binary.resolve(strict=True)
    if args.writer is not None:
        args.writer = args.writer.resolve(strict=True)
    with TemporaryDirectory() as tmp:
        counts = check(args, Path(tmp))
    print(f"Verified {sum(counts.values())} batch prices and 12 direct checks: {dict(counts)}")
