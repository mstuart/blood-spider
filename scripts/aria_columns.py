"""Check positional fields after a grid recycles a slot for another column."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def grid(first="Orders", second="Stock", quantity=7):
    return (
        '<div role="grid"><div role="rowgroup"><div role="row">'
        f'<div role="columnheader">{first}</div><div role="columnheader">{second}</div>'
        '</div></div><div role="row" data-sku="A">'
        '<div role="gridcell"><b>12</b></div>'
        f'<div role="gridcell" data-testid="slot2"><b>{quantity}</b></div></div></div>'
    )


def run(binary, *args, data=None):
    reply = subprocess.run([binary, *args], capture_output=True, input=data, text=True, timeout=15)
    assert reply.returncode in (0, 1), (reply.returncode, reply.stderr)
    return reply


def exercise(args, directory, selector):
    html = directory / "page.html"
    schema = directory / "schema.json"
    earlier, latest = directory / "earlier.json", directory / "latest.json"
    memory = directory / "memory.json"
    schema.write_text(json.dumps(dict(rows="[role=row][data-sku]", key="sku", fields=[
        {"name": "sku", "css": ":scope", "attr": "data-sku"},
        {"name": "stock", "type": "integer", **selector},
    ])))
    writer = args.writer or args.binary
    for path, quantity in [(earlier, 4), (latest, 5)]:
        html.write_text(grid(quantity=quantity))
        assert run(writer, "record", html, "--schema", schema, "--output", path).returncode == 0
    assert run(writer, "learn", earlier, latest, "--approve", "--output", memory).returncode == 0
    valid = [grid(), grid(second="<em>STOCK</em>")]
    same_number = grid("Stock", "Orders", 5)
    drift = [
        grid("Stock", "Orders"),
        same_number,  # Even the saved number can be wrong.
        grid("Other", "Returns"), grid("Stock", "STOCK"),
        grid().replace('role="columnheader">Stock', 'role="columnheader" hidden>Stock'),
        grid().replace('role="gridcell"', 'role="gridcell" aria-colspan="2"'),
        grid().replace('role="rowgroup"', 'role="rowgroup" aria-hidden="true"'),
        grid().replace('role="columnheader">Stock', 'role="columnheader" aria-colindex="1">Stock'),
        grid().replace('role="grid"', 'role="presentation"'),
    ]
    checks = 0
    for source, path in [("--baseline", latest), ("--memory", memory)]:
        original = path.read_bytes()
        for options in [(), ("--recover-at", "75")]:
            flags = (source, path, *options)
            pages = valid + drift
            frames = "".join(json.dumps(page) + "\n" for page in pages)
            batch = run(args.binary, "batch", "extract", *flags, data=frames)
            for i, line in enumerate(batch.stdout.splitlines()):
                (row,) = json.loads(line)["rows"]
                accepted = i < len(valid) or args.before
                value = (5 if pages[i] == same_number else 7) if accepted else None
                status = "ok" if accepted else "drift"
                assert row["ok"] == accepted and row["data"] == {"sku": "A", "stock": value}, (i, row)
                assert row["status"]["stock"] == status, row
                checks += 1
            assert len(batch.stdout.splitlines()) == len(pages)
            html.write_text(drift[0])
            result = run(args.binary, "extract", html, *flags)
            (detail,) = json.loads(result.stdout)
            assert result.returncode == (0 if args.before else 1)
            assert detail["data"]["stock"] == (7 if args.before else None)
            check = detail["checks"][1]
            if args.before:
                assert check["confidence"] == 100 and check["status"] == "ok"
            else:
                assert check["status"] == "drift" and "ARIA column" in check["detail"]
            checks += 1
        assert path.read_bytes() == original
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--before", action="store_true", help="Reproduce the unguarded behavior")
    parser.add_argument("--writer", type=Path, help="Create files using an earlier build")
    args = parser.parse_args()
    args.binary = args.binary.resolve(strict=True)
    if args.writer:
        args.writer = args.writer.resolve(strict=True)
    with TemporaryDirectory() as folder:
        count = sum(exercise(args, Path(folder), selector)
                    for selector in ({"css": "div:nth-child(2)"}, {"xpath": "./div[2]/b"}))
    print(f"Checked {count} ARIA column projections across baseline and memory modes")
