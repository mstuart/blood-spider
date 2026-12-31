"""Generate every ordering of three products in reused row slots. Offline only."""

import argparse
import itertools
import json
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

SCHEMA = {
    "rows": "article",
    "key": "slot",
    "fields": [
        {"name": "slot", "css": ":scope", "attr": "data-slot"},
        {"name": "price", "css": ".price", "type": "integer", "witness": "[itemprop=price]"},
    ],
}
SLOTS = (1, 2, 3)


def page(order, price_base, moved=False, reverse=False):
    style = "amount" if moved else "price"
    return "".join(
        f'<article data-slot="{slot}" data-sku="P-{order[slot - 1]}">'
        f'<b class="{style}" itemprop="price">{price_base + order[slot - 1]}</b></article>'
        for slot in (reversed(SLOTS) if reverse else SLOTS)
    )


def evaluate(binary, source, flag, saved):
    counts = Counter()
    for order, moved, recover in itertools.product(itertools.permutations(SLOTS), (False, True), (False, True)):
        source.write_text(page(order, 30, moved, reverse=True))
        options = ["--recover-at", "75"] if recover else []
        job = subprocess.run([binary, "extract", source, flag, saved, *options],
                             text=True, capture_output=True, timeout=10)
        if job.returncode not in (0, 1):
            raise RuntimeError(job.stderr)
        rows = json.loads(job.stdout)
        if [r["key"] for r in rows] != [str(i) for i in reversed(SLOTS)]:
            raise ValueError("unexpected rows or order")
        if job.returncode != int(any(not r["ok"] for r in rows)):
            raise ValueError("exit code disagrees with row statuses")
        for row in rows:
            slot = int(row["key"])
            value = row["data"]["price"]
            status = row["checks"][1]["status"]
            if row["data"]["slot"] != row["key"] or row["ok"] != (value is not None):
                raise ValueError("unexpected slot or row status")
            if order[slot - 1] != slot:
                expected, wanted = "drift", None
            elif moved and not recover:
                expected, wanted = "candidate", None
            else:
                expected, wanted = "recovered" if moved else "ok", 30 + slot
            if value != wanted:
                counts["lost" if value is None else "wrong"] += 1
            elif status != expected:
                counts["wrong_status"] += 1
            else:
                counts[status] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--recorder", type=Path, help="Use an older binary to save both layouts.")
    args = parser.parse_args()
    binary = args.binary.resolve()
    recorder = (args.recorder or binary).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source, schema = root / "page.html", root / "schema.json"
        schema.write_text(json.dumps(SCHEMA))
        first, second, memory = root / "first.json", root / "second.json", root / "memory.json"
        for base, output in [(10, first), (20, second)]:
            source.write_text(page(SLOTS, base))
            subprocess.run([recorder, "record", source, "--schema", schema, "--output", output],
                           check=True, timeout=10)
        subprocess.run([recorder, "learn", first, second, "--approve", "--output", memory],
                       check=True, timeout=10)
        results = {"baseline": evaluate(binary, source, "--baseline", second),
                   "memory": evaluate(binary, source, "--memory", memory)}
    print(json.dumps(results, indent=2))
    raise SystemExit(int(any(counts["wrong"] or counts["lost"] or counts["wrong_status"]
                             for counts in results.values())))


if __name__ == "__main__":
    main()
