"""Check explicit form labels on CSS and XPath fields in saved layouts."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def page(label="Adult fare", *, target="fare", extra="", hidden="", value=54):
    return (
        f'<form><div><input id="fare" value="{value}"></div>'
        f'<label for="{target}"{hidden}>{label}</label>'
        f'<div><input id="other" value="17"></div>{extra}</form>'
    )


CASES = [
    (page(), 54),
    (page("ADULT <em>fare</em>", value=93), 93),
    (page(extra='<label for="other">Child fare</label>', value=12), 12),
    (page("Child fare"), None),
    (page(target="other"), None),
    (page(hidden=" hidden"), None),
    (page(hidden=' aria-hidden="true"'), None),
    (page(extra='<label for="fare">Child fare</label>'), None),
    (page(extra='<label for="fare">Adult fare</label>'), None),
]


def run(exe, *args, stdin=None):
    reply = subprocess.run([exe, *args], check=False, capture_output=True, input=stdin, text=True, timeout=30)
    assert reply.returncode in (0, 1), (reply.stderr, reply.returncode)
    return reply


def exercise(exe, writer, base, selector, before):
    html = base / "page.html"
    schema = base / "schema.json"
    saved = base / "snapshot.json"
    field = {"name": "price", "type": "integer", "attr": "value", **selector}
    schema.write_text(json.dumps({"fields": [field]}))
    html.write_text(page(value=42))
    assert run(writer, "record", html, "--schema", schema, "--output", saved).returncode == 0
    samples = "".join(json.dumps(source) + "\n" for source, _ in CASES)
    for threshold in (None, 75, 90):
        args = ["--baseline", saved]
        if threshold:
            args.extend(["--recover-at", str(threshold)])
        batch = run(exe, "batch", "extract", *args, stdin=samples)
        for (source, wanted), line in zip(CASES, batch.stdout.splitlines(), strict=True):
            html.write_text(source)
            detailed = run(exe, "extract", html, *args)
            (row,) = json.loads(detailed.stdout)
            (compact,) = json.loads(line)["rows"]
            expected = 54 if wanted is None and before else wanted
            for result in (row, compact):
                assert result["data"]["price"] == expected, (source, threshold, result)
                assert result["ok"] == (expected is not None)
            assert detailed.returncode == int(expected is None)
            (check,) = row["checks"]
            assert check["status"] == compact["status"]["price"]
            if before and wanted is None:
                assert check["confidence"] == 100


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--writer", type=Path, help="Record with an older executable")
    parser.add_argument("--before", action="store_true", help="Reproduce 0.23 behavior")
    options = parser.parse_args()
    exe = options.binary.resolve(strict=True)
    writer = (options.writer or exe).resolve(strict=True)
    with TemporaryDirectory() as folder:
        for selector in ({"css": "#fare"}, {"xpath": "//input[@id='fare']"}):
            exercise(exe, writer, Path(folder), selector, options.before)
    print("Verified 108 price projections across both modes and both selector types")


if __name__ == "__main__":
    main()
