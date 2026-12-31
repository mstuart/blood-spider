"""Compare explicit, enclosing and group labels in saved CSS and XPath layouts."""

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


def wrapping_cases():
    field = '<input id="fare" value="54">'
    for template in (
        "<label>{field}Adult fare</label>",
        '<label for="fare">{field}Adult fare</label>',
        "<label><span>{field}</span>Adult <em>fare</em></label>",
        "<fieldset><legend>Adult fare</legend><div>{field}</div></fieldset>",
    ):
        base = template.format(field=field)
        yield base.replace("54", "42"), [
            (base, 54),
            (base.replace("Adult", "ADULT").replace("54", "89"), 89),
            (base.replace("Adult", "Child"), None),
            (base.replace("Adult", "Youth"), None),
        ]


def exercise(exe, writer, base, selector, before, original, cases):
    html = base / "page.html"
    schema = base / "schema.json"
    saved = base / "snapshot.json"
    field = {"name": "price", "type": "integer", "attr": "value", **selector}
    schema.write_text(json.dumps({"fields": [field]}))
    html.write_text(original)
    assert run(writer, "record", html, "--schema", schema, "--output", saved).returncode == 0
    samples = "".join(json.dumps(source) + "\n" for source, _ in cases)
    for threshold in (None, 75, 90):
        args = ["--baseline", saved]
        if threshold:
            args.extend(["--recover-at", str(threshold)])
        batch = run(exe, "batch", "extract", *args, stdin=samples)
        for (source, wanted), line in zip(cases, batch.stdout.splitlines(), strict=True):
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
    parser.add_argument("--before", action="store_true", help="Reproduce the prior release for the selected group")
    parser.add_argument("--enclosed", action="store_true", help="Check enclosing labels and fieldset legends")
    options = parser.parse_args()
    exe = options.binary.resolve(strict=True)
    writer = (options.writer or exe).resolve(strict=True)
    groups = list(wrapping_cases()) if options.enclosed else [(page(value=42), CASES)]
    total = 0
    with TemporaryDirectory() as folder:
        for selector in ({"css": "#fare"}, {"xpath": "//input[@id='fare']"}):
            for original, cases in groups:
                exercise(exe, writer, Path(folder), selector, options.before, original, cases)
                total += len(cases) * 6
    print(f"Verified {total} price projections across both modes and both selector types")


if __name__ == "__main__":
    main()
