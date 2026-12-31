"""Check named ARIA groups on local pages with matching field labels and witnesses."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import SCHEMA, run

BINDINGS = ("group-label", "group-ids", "radiogroup-label", "radiogroup-ids")
UPDATES = ("value", "spaces", "new-id", "outer", "unrelated")
REVIEW = (
    "billing",
    "same-value",
    "role",
    "missing-role",
    "unnamed",
    "long",
    "deep",
    "inner",
    "ambiguous",
    "hidden",
    "dangling",
    "duplicate-idref",
    "self",
    "overridden",
)


def page(case):
    rows = []
    for i, binding in enumerate(BINDINGS):
        role, method = binding.split("-")
        value = 10000 + i if case in {"before", "same-value"} else 20000 + i
        title = "Billing address" if case in {"billing", "same-value"} else "Shipping address"
        if case == "long":
            title = "x" * 90
        elif case == "spaces":
            title = " SHIPPING&nbsp; address "
        key = f"t{i}" if case != "new-id" else f"new{i}"
        ref = key
        if case == "dangling":
            ref = "missing"
        elif case == "duplicate-idref":
            ref = f"{key} {key}"
        elif case == "self":
            ref = f"section{i}"
        hidden = " hidden" if case == "hidden" else ""
        heading = f'<h2 id="{key}"{hidden}>{title}</h2>'
        if case == "ambiguous":
            heading *= 2
        if case == "overridden":
            heading = heading.replace("Shipping", "Billing")
        name = f'aria-label="{title}"'
        if method == "ids" or case in {
            "ambiguous",
            "hidden",
            "dangling",
            "duplicate-idref",
            "self",
            "overridden",
        }:
            name += f' aria-labelledby="{ref}"'
        if case == "unnamed":
            name = ""
        if case == "role":
            role = "radiogroup" if role == "group" else "group"
        elif case == "missing-role":
            role = "region"
        kind = 'type="radio" checked' if binding.startswith("radio") else 'type="text"'
        # Keep the pre-existing ancestor anchor and both value checks unchanged.
        control = (
            f'<div id="slot{i}"><input {kind} id="i{i}" name="zip" value="{value}">'
            f'<label for="i{i}">Postal code</label></div>'
        )
        if case == "deep":
            control = "<div>" * 7 + control + "</div>" * 7
        elif case == "inner":
            control = f'<div role="group">{control}</div>'
        group = f'<section id="section{i}" role="{role}" {name}>{heading}{control}</section>'
        if case == "outer":
            group = f'<div role="group" aria-label="Other">{group}</div>'
        elif case == "unrelated":
            group += '<div role="group" aria-label="Billing address"></div>'
        rows.append(f'<form data-key="{binding}">{group}<output value="{value}"></output></form>')
    return "".join(rows if case == "before" else reversed(rows))


def evaluate(binary, source, saved, option="--baseline"):
    results = {}
    for mode, flags in (("strict", []), ("recover", ["--recover-at", "75"])):
        counts = {"accepted": 0, "withheld": 0, "wrong": 0, "lost": 0}
        failures = []
        for case in UPDATES + REVIEW:
            source.write_text(page(case))
            proc = run(binary, "extract", source, option, saved, *flags)
            if proc.returncode not in (0, 1):
                raise RuntimeError(proc.stderr)
            rows = json.loads(proc.stdout)
            if [row["key"] for row in rows] != list(reversed(BINDINGS)):
                raise ValueError("row identity changed")
            missing = False
            for row in rows:
                key = row["key"]
                actual = row["data"]["zip"]
                expected = str(20000 + BINDINGS.index(key)) if case in UPDATES else None
                if row["data"]["binding"] != key or row["ok"] != (actual is not None):
                    raise ValueError("verification disagrees with output")
                missing |= actual is None
                if actual == expected:
                    counts["withheld" if actual is None else "accepted"] += 1
                else:
                    counts["lost" if actual is None else "wrong"] += 1
                    failures.append([case, key, actual, expected])
            if proc.returncode != int(missing):
                raise ValueError("unexpected exit code")
        results[mode] = {"counts": counts, "failures": failures}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    current = args.current.resolve()
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        schema, source = root / "schema.json", root / "page.html"
        schema.write_text(json.dumps(SCHEMA))
        for name, binary in (("current", current), ("previous", args.previous)):
            if not binary:
                continue
            binary = binary.resolve()
            saved = root / f"{name}.json"
            source.write_text(page("before"))
            run(binary, "record", source, "--schema", schema, "--output", saved).check_returncode()
            results[name] = evaluate(binary, source, saved)
            if name == "previous":
                results["upgraded"] = evaluate(current, source, saved)
                second, memory = root / "second.json", root / "memory.json"
                source.write_text(page("value"))
                run(binary, "record", source, "--schema", schema, "--output", second).check_returncode()
                run(binary, "learn", saved, second, "--approve", "--output", memory).check_returncode()
                results["prior_memory"] = evaluate(current, source, memory, "--memory")
    print(json.dumps(results, indent=2))
    raise SystemExit(
        any(
            mode["failures"] for key, modes in results.items() if key != "previous" for mode in modes.values()
        )
    )


if __name__ == "__main__":
    main()
