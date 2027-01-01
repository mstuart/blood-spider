"""Check explicit inline CSS on prices against saved, active baselines.

Labels cover display, visibility, content-visibility and line-through in
text-decoration or text-decoration-line. No cascade or layout inference.
"""

import argparse
from collections import Counter
from itertools import permutations
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


ACTIVE = [
    "display:inline; visibility:visible; content-visibility:visible",
    "text-decoration:blue wavy underline",
    "text-decoration-line:overline underline",
    "text-decoration:line-throughish",
    "text-decoration-line:line-through-old",
    "text-decoration:line-/**/through",
    "display:n one",
    "font-family:'a;display:none;b'",
    r"font-family:'a\';visibility:hidden;b'",
    "/* ;text-decoration:line-through; */ color:green",
    "--text-decoration:line-through",
]
HIDDEN = [
    "display:none",
    "DISPLAY:/**/none ! /**/ IMPORTANT",
    "visibility: /**/hidden",
    "color:red; visibility/**/:collapse",
    "content-visibility:/**/hidden!important",
    r"d\69 splay:n\6f ne",
    r"font-family:'a;display:inline;b';visibilit\y:hidd\65 n",
]
STRUCK = [
    "text-decoration:line-through",
    "text-decoration:rgb(1, 2, 3)/**/LINE-THROUGH solid !important",
    r"text-decoration-line:underline l\69 ne-through",
    *("text-decoration:" + " ".join(p)
      for p in permutations(("line-through", "red", "dotted"))),
    *("text-decoration-line:" + " ".join(p)
      for p in permutations(("line-through", "underline", "overline"))),
]
GROUPS = {"active": ACTIVE, "hidden": HIDDEN, "struck": STRUCK}
LABELS = {css: label for label, group in GROUPS.items() for css in group}


def chromium_labels(binary):
    helper = Path(__file__).resolve().parents[1] / "renderer" / "inline-style.mjs"
    result = subprocess.check_output(["node", helper, binary], input=json.dumps(list(LABELS)),
                                     text=True, timeout=45)
    observed = json.loads(result)
    if observed != LABELS:
        raise AssertionError([(css, label, observed.get(css)) for css, label in LABELS.items()
                              if observed.get(css) != label])
    print(f"Chromium confirmed {len(LABELS)} computed-style labels")


def page(witness, css=None):
    price = '<b class="price" data-field="price">42</b>'
    proof = '<i class="proof">42</i>' if witness else ""
    if css is not None:
        styled = f'<span style="{css}">{proof if witness else "42"}</span>'
        if witness:
            proof = styled
        else:
            price = price.replace("42", styled)
    return f"<p>Price {price}{proof}<em>54</em></p>"


def check(binary, folder):
    failures = []
    schema, source, saved = [folder / name for name in ("schema.json", "page.html", "saved.json")]
    for role in ("wrapper", "witness"):
        witness = role == "witness"
        field = {"name": "price", "css": ".price", "type": "integer"}
        if witness:
            field["witness"] = ".proof"
        schema.write_text(json.dumps({"fields": [field]}))
        source.write_text(page(witness))
        subprocess.run([binary, "record", source, "--schema", schema, "--output", saved],
                       check=True, timeout=30)
        frames = "".join(json.dumps(page(witness, css)) + "\n" for css in LABELS)
        for mode, flags in [("strict", []), ("recover", ["--recover-at", "75"])]:
            result = subprocess.run([binary, "batch", "extract", "--baseline", saved, *flags],
                                    input=frames, capture_output=True, text=True, timeout=30)
            lines = result.stdout.splitlines()
            if result.returncode != 1 or len(lines) != len(LABELS):
                raise RuntimeError((role, mode, result.returncode, len(lines), result.stderr))
            for (css, label), line in zip(LABELS.items(), lines):
                reply = json.loads(line)
                row, = reply["rows"]
                active = label == "active"
                expected = (active, active, "ok" if active else "drift", 42 if active else None)
                actual = (reply["ok"], row["ok"], row["status"]["price"], row["data"]["price"])
                if actual != expected:
                    failures.append((role, mode, label, css, actual))
    counts = Counter(label for _, _, label, _, _ in failures)
    details = ", ".join(f"{counts[label]} {label}" for label in GROUPS)
    print(f"{binary} had {len(failures)} mismatches in {4 * len(LABELS)} price checks ({details})")
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--compare", type=Path, help="Report mismatches on an older CLI")
    parser.add_argument("--chromium", type=Path, help="Check the labels with local Chromium")
    args = parser.parse_args()
    print(f"Checking {len(ACTIVE)} active, {len(HIDDEN)} hidden, {len(STRUCK)} struck")
    if args.chromium:
        chromium_labels(args.chromium.resolve(strict=True))
    with TemporaryDirectory() as tmp:
        if args.compare:
            check(args.compare.resolve(strict=True), Path(tmp))
        failures = check(args.binary.resolve(strict=True), Path(tmp))
        if failures:
            raise AssertionError(f"First mismatch was {failures[0]}")


if __name__ == "__main__":
    main()
