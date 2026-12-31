"""Check saved stock projections under two-level HTML table headings."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def page(first="East", second="West", stock=7):
    return (
        '<table><thead><tr><th rowspan="2">Product</th>'
        f'<th colspan="2">{first}</th><th colspan="2">{second}</th></tr>'
        '<tr><th>Stock</th><th>Orders</th><th>Stock</th><th>Orders</th></tr></thead>'
        '<tbody><tr data-sku="A"><th scope="row">Pen</th><td>30</td><td>18</td>'
        f'<td><b data-testid="slot4">{stock}</b></td><td>12</td></tr></tbody></table>'
    )


def run(binary, *args, data=None):
    result = subprocess.run([binary, *args], text=True, input=data, capture_output=True, timeout=15)
    assert result.returncode in (0, 1), (result.returncode, result.stderr)
    return result


def exercise(args, folder, selector):
    path = folder / "page.html"
    schema = folder / "schema.json"
    first, latest, memory = [folder / f"{name}.json" for name in ("first", "latest", "memory")]
    schema.write_text(json.dumps(dict(rows="tbody tr", key="sku", fields=[
        dict(name="sku", css=":scope", attr="data-sku"),
        dict(name="west_stock", type="integer", **selector),
    ])))
    writer = args.writer or args.binary
    for saved, stock in [(first, 4), (latest, 5)]:
        path.write_text(page(stock=stock))
        assert run(writer, "record", path, "--schema", schema, "--output", saved).returncode == 0
    assert run(writer, "learn", first, latest, "--approve", "--output", memory).returncode == 0

    valid = [page(), page(second="<em> WEST </em>"), page(first="South")]
    recycled = page("West", "East", 5)
    drift = [
        page("West", "East"), recycled, page("West", "West"),
        page().replace("<th>Stock</th><th>Orders</th>", "<th>Orders</th><th>Stock</th>"),
        page().replace(">Orders<", ">Stock<"),
        page().replace('colspan="2">West', 'colspan="3">West'),
        page().replace('colspan="2">West', 'colspan="2" hidden>West'),
        page().replace('rowspan="2"', 'rowspan="3"'),
        page().replace("<td>18", '<td rowspan="2">18'),
        page().replace("<td>12</td>", ""),
    ]
    pages = valid + drift
    frames = "".join(json.dumps(html) + "\n" for html in pages)
    checks = 0
    for source, saved in [("--baseline", latest), ("--memory", memory)]:
        original = saved.read_bytes()
        for options in [(), ("--recover-at", "75")]:
            flags = (source, saved, *options)
            result = run(args.binary, "batch", "extract", *flags, data=frames)
            for i, (html, line) in enumerate(zip(pages, result.stdout.splitlines(), strict=True)):
                output = json.loads(line)
                (row,) = output["rows"]
                accepted = args.before or i < len(valid)
                value = 5 if html == recycled else 7
                assert output["ok"] == row["ok"] == accepted, (i, flags, row)
                assert row["data"] == dict(sku="A", west_stock=value if accepted else None), row
                assert row["status"]["west_stock"] == ("ok" if accepted else "drift"), row
                checks += 1
            path.write_text(recycled)
            result = run(args.binary, "extract", path, *flags)
            (row,) = json.loads(result.stdout)
            finding = row["checks"][1]
            assert result.returncode == (0 if args.before else 1), row
            if args.before:
                assert finding["confidence"] == (100 if "witness" in selector else 60), row
                assert finding["status"] == "ok" and row["data"]["west_stock"] == 5, row
            else:
                assert finding["status"] == "drift" and "grouped column" in finding["detail"], row
                assert row["data"]["west_stock"] is None and not finding["value"], row
            checks += 1
        assert saved.read_bytes() == original
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--writer", type=Path, help="Create references with a previous build")
    parser.add_argument("--before", action="store_true", help="Reproduce unguarded behavior")
    args = parser.parse_args()
    args.binary = args.binary.resolve(strict=True)
    if args.writer:
        args.writer = args.writer.resolve(strict=True)
    with TemporaryDirectory() as folder:
        count = sum(exercise(args, Path(folder), selector) for selector in (
            {"css": "td:nth-child(4)"}, {"xpath": "./td[3]/b", "witness": "[data-testid=slot4]"},
        ))
    print(f"Checked {count} grouped column projections across baseline and memory modes")
