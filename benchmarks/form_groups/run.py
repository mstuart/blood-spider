"""Compare field meaning with four forms of individual labels on synthetic pages."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

SCHEMA = {
    "rows": "form",
    "key": "binding",
    "fields": [
        {"name": "binding", "css": ":scope", "attr": "data-key"},
        {"name": "zip", "css": "input", "attr": "value", "witness": "output"},
    ],
}
BINDINGS = ("explicit", "wrapped", "aria", "referenced")
TITLE = "<legend>Shipping address</legend>"
ACCEPT = {
    "updated": TITLE,
    "formatted": "<legend>   SHIPPING\n <em>address</em> </legend>",
    "spaces": "<legend>shipping&nbsp;address</legend>",
    "other-group": TITLE,
    "outer-change": TITLE,
}
WITHHOLD = {
    "billing": "<legend>Billing address</legend>",
    "same-value": "<legend>Billing address</legend>",
    "lost": "",
    "hidden": "<legend hidden>Shipping address</legend>",
    "duplicate": TITLE * 2,
    "overlong": "<legend>" + "A" * 90 + "</legend>",
    "nested-unnamed": TITLE,
    "deep": TITLE,
}


def page(name, legend):
    rows = []
    for i, binding in enumerate(BINDINGS):
        value = str(10000 + i if name in {"before", "same-value"} else 20000 + i)
        attrs = f'id="i{i}" name="zip" value="{value}"'
        control = {
            "explicit": f'<input {attrs}><label for="i{i}">Postal code</label>',
            "wrapped": f"<label><input {attrs}>Postal code</label>",
            "aria": f'<input {attrs} aria-label="Postal code">',
            "referenced": f'<input {attrs} aria-labelledby="l{i}"><span id="l{i}">Postal code</span>',
        }[binding]
        if name == "nested-unnamed":
            control = f"<fieldset>{control}</fieldset>"
        if name == "deep":
            control = "<div>" * 9 + control + "</div>" * 9
        group = f"<fieldset>{legend}<div>{control}</div></fieldset>"
        if name == "other-group":
            group += "<fieldset><legend>Billing address</legend></fieldset>"
        if name == "outer-change":
            group = f"<fieldset><legend>Delivery</legend>{group}</fieldset>"
        rows.append(f'<form data-key="{binding}">{group}<output value="{value}"></output></form>')
    return "".join(rows if name == "before" else reversed(rows))


def run(binary, *args):
    return subprocess.run([binary, *args], capture_output=True, timeout=10, text=True)


def evaluate(binary, saved, source, option="--baseline"):
    report = {}
    for mode, flags in (("strict", []), ("recover", ["--recover-at", "75"])):
        counts = dict(accepted=0, withheld=0, wrong=0, lost=0)
        failures = []
        for name, legend in {**ACCEPT, **WITHHOLD}.items():
            source.write_text(page(name, legend), encoding="utf-8")
            proc = run(binary, "extract", source, option, saved, *flags)
            if proc.returncode not in (0, 1):
                raise RuntimeError(proc.stderr)
            rows = json.loads(proc.stdout)
            if [row["key"] for row in rows] != list(reversed(BINDINGS)):
                raise ValueError("row order or key changed")
            missing = False
            for row in rows:
                actual = row["data"]["zip"]
                binding = row["key"]
                expected = str(20000 + BINDINGS.index(binding)) if name in ACCEPT else None
                if row["data"]["binding"] != binding or row["ok"] != (actual is not None):
                    raise ValueError("row identity or verification disagrees with output")
                missing |= actual is None
                if actual != expected:
                    counts["lost" if actual is None else "wrong"] += 1
                    failures.append([name, binding, actual, expected])
                else:
                    counts["withheld" if actual is None else "accepted"] += 1
            if proc.returncode != int(missing):
                raise ValueError("unexpected exit code")
        report[mode] = dict(counts=counts, failures=failures)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("--previous", type=Path, help="compare and test its unmodified saved layout")
    args = parser.parse_args()
    binaries = {"current": args.current}
    if args.previous:
        binaries["previous"] = args.previous
    report = {}
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        schema, source, saved = root / "schema.json", root / "page.html", root / "layout.json"
        schema.write_text(json.dumps(SCHEMA))
        for name, binary in binaries.items():
            source.write_text(page("before", TITLE))
            saved.unlink(missing_ok=True)
            record = run(binary.resolve(), "record", source, "--schema", schema, "--output", saved)
            record.check_returncode()
            result = evaluate(binary.resolve(), saved, source)
            report[name] = dict(sha256=hashlib.sha256(binary.read_bytes()).hexdigest(), **result)
            if name == "previous":
                report["upgraded"] = evaluate(args.current.resolve(), saved, source)
                other, memory = root / "second.json", root / "memory.json"
                source.write_text(page("updated", TITLE))
                run(binary.resolve(), "record", source, "--schema", schema, "--output", other).check_returncode()
                run(binary.resolve(), "learn", saved, other, "--approve", "--output", memory).check_returncode()
                report["prior_memory"] = evaluate(args.current.resolve(), memory, source, "--memory")
    print(json.dumps(report, indent=2))
    raise SystemExit(any(
        result[mode]["failures"]
        for name, result in report.items() if name != "previous"
        for mode in ("strict", "recover")
    ))


if __name__ == "__main__":
    main()
