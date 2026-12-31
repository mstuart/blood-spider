"""Check repeated postal-code fields in named forms and regions. Offline fixtures only."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import SCHEMA, run

KINDS = ("form", "aria-form", "region", "section", "external")
ROWS = [(kind, side) for kind in KINDS for side in (0, 1)]
TITLES = ("Shipping address", "Billing address")
UPDATES = ("value", "spacing", "new-ids", "outer", "other")
REVIEW = ("swapped", "same-value", "unnamed", "hidden", "duplicate", "missing", "long", "overridden")
OWNERS = ("reassigned", "missing-owner", "duplicate-owner", "wrong-owner-kind")


def row(i, kind, side, case):
    original = TITLES[side]
    title = TITLES[1 - side] if case in ("swapped", "same-value", "overridden") else original
    if case == "spacing":
        title = title.upper().replace(" ", "&nbsp; ")
    if case == "long":
        title = "X" * 90
    suffix = f"new{i}" if case == "new-ids" else str(i)
    ref = f"title{suffix}"
    hidden = " hidden" if case == "hidden" else ""
    heading = f'<h2 id="{ref}"{hidden}>{title}</h2>'
    if case == "duplicate":
        heading *= 2
    if case == "missing":
        heading = ""
    name = f'aria-label="{title}"'
    if side or case in {"hidden", "duplicate", "missing", "overridden"}:
        name = f'aria-labelledby="{ref}" aria-label="{original}"'
    if case == "unnamed":
        name = ""
    # The field, inner group, immediate anchor and separate value witness
    # continue to agree even if the surrounding address names swap.
    value = (10000 if case in ("before", "same-value") else 20000) + i
    owner = ""
    after = ""
    if kind == "external":
        target = f"form{suffix}"
        after = f'<form id="{target}" {name}>{heading}</form>'
        after += f'<form id="other{i}" aria-label="{TITLES[1 - side]}"></form>'
        if case == "reassigned":
            target = f"other{i}"
        elif case == "missing-owner":
            target = "absent"
        elif case == "duplicate-owner":
            after += f'<div id="{target}"></div>'
        elif case == "wrong-owner-kind":
            after = f'<div id="{target}" role="form" {name}>{heading}</div>'
        elif case == "other":
            after = after.replace(f'aria-label="{TITLES[1 - side]}"', 'aria-label="Other"')
        owner = f'form="{target}"'
    field = (
        f'<div id="slot{i}" role="group" aria-label="Location">'
        f'<input {owner} id="p{i}" name="zip" value="{value}">'
        f'<label for="p{i}">Postal code</label></div>'
    )
    if kind == "external":
        # A broken explicit reference must never fall back to this enclosing form.
        group = f'<form aria-label="{original}">{field}</form>{after}'
    else:
        tag = kind if kind in ("form", "section") else "div"
        role = {"aria-form": 'role="form"', "region": 'role="region"'}.get(kind, "")
        group = f"<{tag} {role} {name}>{heading}{field}</{tag}>"
    if case == "outer":
        group = f'<section aria-label="Preferences">{group}</section>'
    if case == "other":
        group += '<div role="region" aria-label="Other"></div>'
    return f'<article data-key="{i}">{group}<output value="{value}"></output></article>'


def page(case):
    rows = [row(i, kind, side, case) for i, (kind, side) in enumerate(ROWS)]
    return "".join(rows if case == "before" else reversed(rows))


def evaluate(binary, source, saved, flag="--baseline"):
    modes = {}
    for mode, options in (("strict", []), ("recover", ["--recover-at", "75"])):
        counts = {"accepted": 0, "withheld": 0, "wrong": 0, "lost": 0}
        errors = []
        for case in UPDATES + REVIEW + OWNERS:
            source.write_text(page(case))
            job = run(binary, "extract", source, flag, saved, *options)
            if job.returncode not in (0, 1):
                raise RuntimeError(job.stderr)
            items = json.loads(job.stdout)
            if [r["key"] for r in items] != [str(i) for i in reversed(range(len(ROWS)))]:
                raise ValueError("wrong order or identities")
            if job.returncode != int(any(not r["ok"] for r in items)):
                raise ValueError("wrong exit status")
            for item in items:
                key = item["key"]
                i = int(key)
                actual = item["data"]["zip"]
                if item["data"]["binding"] != key or item["ok"] != (actual is not None):
                    raise ValueError("binding or status disagrees with output")
                review = case in REVIEW or (case in OWNERS and ROWS[i][0] == "external")
                wanted = None if review else str(20000 + i)
                if actual == wanted:
                    counts["withheld" if review else "accepted"] += 1
                else:
                    counts["lost" if actual is None else "wrong"] += 1
                    errors.append([case, key, actual, wanted])
        modes[mode] = {"counts": counts, "failures": errors}
    return modes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    current = args.current.resolve()
    results = {}
    hashes = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        schema, source = root / "schema.json", root / "page.html"
        schema.write_text(json.dumps({**SCHEMA, "rows": "article"}))
        for name, binary in (("current", current), ("previous", args.previous)):
            if not binary:
                continue
            binary = binary.resolve()
            hashes[name] = hashlib.sha256(binary.read_bytes()).hexdigest()
            saved = root / f"{name}.json"
            source.write_text(page("before"))
            run(binary, "record", source, "--schema", schema, "--output", saved).check_returncode()
            results[name] = evaluate(binary, source, saved)
            if name == "previous":
                results["upgraded"] = evaluate(current, source, saved)
                second, memory = root / "other.json", root / "memory.json"
                source.write_text(page("value"))
                run(binary, "record", source, "--schema", schema, "--output", second).check_returncode()
                run(binary, "learn", saved, second, "--approve", "--output", memory).check_returncode()
                results["prior_memory"] = evaluate(current, source, memory, "--memory")
    print(json.dumps({"sha256": hashes, "results": results}, indent=2))
    raise SystemExit(
        any(
            mode["failures"]
            for name, modes in results.items()
            if name != "previous"
            for mode in modes.values()
        )
    )


if __name__ == "__main__":
    main()
