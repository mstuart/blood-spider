"""Exercise saved row headings after sorting a table or recycling grid slots."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def page(grid, rows):
    labels = ("City", "Rent", "Tax")
    if grid:
        head = "".join(f'<div role="columnheader">{title}</div>' for title in labels)
        body = "".join(
            f'<div role="row" data-id="{key}"><div role="rowheader">{city}</div>'
            f'<div role="gridcell">450</div><div role="gridcell">'
            f'<b class="amount" data-testid="tax">{tax}</b></div></div>'
            for key, city, tax in rows
        )
        return f'<div role="grid"><div role="row">{head}</div>{body}</div>'
    head = "".join(f"<th>{title}</th>" for title in labels)
    body = "".join(
        f'<tr data-id="{key}"><th scope="row">{city}</th><td>450</td>'
        f'<td><b class="amount" data-testid="tax">{tax}</b></td></tr>'
        for key, city, tax in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def run(binary, *args, data=None):
    result = subprocess.run([binary, *args], text=True, input=data, capture_output=True, timeout=15)
    assert result.returncode in (0, 1), (result.returncode, result.stderr)
    return result


def exercise(args, folder, grid):
    path = folder / "page.html"
    spec = folder / "schema.json"
    first, latest, memory = [folder / f"{name}.json" for name in ("first", "latest", "memory")]
    spec.write_text(json.dumps(dict(rows="[role=row][data-id]" if grid else "tbody tr", key="slot", fields=[
        dict(name="slot", css=":scope", attr="data-id"),
        dict(name="tax", css=".amount", type="integer", witness="[data-testid=tax]"),
    ])))
    writer = args.writer or args.binary
    for saved, tax in [(first, 3), (latest, 5)]:
        path.write_text(page(grid, [(1, "Boston", tax), (2, "Miami", 4)]))
        assert run(writer, "record", path, "--schema", spec, "--output", saved).returncode == 0
    assert run(writer, "learn", first, latest, "--approve", "--output", memory).returncode == 0

    # Only the slot assignments differ between the valid and recycled cases.
    moved = [(2, "Miami", 9), (1, "Boston", 12)]
    recycled = [(1, "Miami", 9), (2, "Boston", 12)]
    cases = [
        (moved, set()),
        ([(1, "Boston", 12), (2, "Orlando", 9)], set()),
        ([(2, " <em>MIAMI</em> ", 9), (1, "BOSTON", 12)], set()),
        (recycled, {1, 2}),
        ([(1, "Miami", 5), (2, "Boston", 4)], {1, 2}),
        ([(1, "Boston", 5), (2, "Boston", 4)], {2}),
    ]
    checks = 0
    for source, saved in [("--baseline", latest), ("--memory", memory)]:
        original = saved.read_bytes()
        for options in [(), ("--recover-at", "75")]:
            flags = (source, saved, *options)
            frames = "".join(json.dumps(page(grid, rows)) + "\n" for rows, _ in cases)
            result = run(args.binary, "batch", "extract", *flags, data=frames)
            lines = result.stdout.splitlines()
            assert len(lines) == len(cases)
            for line, (current, conflicts) in zip(lines, cases):
                output = json.loads(line)
                assert output["ok"] == (args.before or not conflicts), (grid, flags, line)
                assert len(output["rows"]) == len(current)
                for row, (key, _, tax) in zip(output["rows"], current):
                    accepted = args.before or key not in conflicts
                    assert row["key"] == str(key) and row["ok"] == accepted, row
                    assert row["data"] == dict(slot=str(key), tax=tax if accepted else None), row
                    assert row["status"]["tax"] == ("ok" if accepted else "drift"), row
                    checks += 1
            path.write_text(page(grid, recycled))
            result = run(args.binary, "extract", path, *flags)
            assert result.returncode == (0 if args.before else 1), result.stderr
            for row, (_, _, tax) in zip(json.loads(result.stdout), recycled, strict=True):
                finding = row["checks"][1]
                if args.before:
                    assert finding["confidence"] == 100 and row["data"]["tax"] == tax, row
                else:
                    assert finding["status"] == "drift" and "row header" in finding["detail"], row
                    assert row["data"]["tax"] is None and not finding["value"], row
                checks += 1
        assert saved.read_bytes() == original
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--writer", type=Path, help="Record snapshots with an older reader")
    parser.add_argument("--before", action="store_true", help="Reproduce the unguarded behavior")
    args = parser.parse_args()
    args.binary = args.binary.resolve(strict=True)
    if args.writer:
        args.writer = args.writer.resolve(strict=True)
    with TemporaryDirectory() as folder:
        count = sum(exercise(args, Path(folder), grid) for grid in (False, True))
    print(f"Checked {count} row projections across table and grid layouts")
