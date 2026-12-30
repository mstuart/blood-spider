"""Compare fields after every permutation of four numeric table columns."""
import argparse
from collections import Counter
from itertools import permutations
import json
from pathlib import Path
import subprocess
import tempfile

COLUMNS = ("List price", "Discount", "Tax", "Shipping")
KEYS = ("purple", "orange", "green")
FIELDS = ("list", "discount", "tax", "shipping")


def document(order, shift):
    def row(key):
        nums = [1000 + shift + 50 * KEYS.index(key) + i * 5 for i in order]
        return (f'<tr data-key="{key}">' + "".join(f"<td>{n}</td>" for n in nums) + "</tr>", nums)
    rows = list(reversed(KEYS)) if shift else KEYS
    head = "".join(f"<th scope=col>{COLUMNS[i]}</th>" for i in order)
    body = "".join(row(key)[0] for key in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def measure(reader, recorder, path):
    def run(binary, *arguments):
        result = subprocess.run([binary, *arguments], cwd=path, capture_output=True, timeout=15)
        if result.returncode not in (0, 1):
            raise SystemExit(result.stderr.decode())
        return result

    fields = [dict(name="id", css=":scope", attr="data-key")]
    for i, name in enumerate(FIELDS, 1):
        query = {"css": f"td:nth-child({i})"} if i % 2 else {"xpath": f"./td[{i}]"}
        fields.append(dict(name=name, type="integer", **query))
    (path / "schema.json").write_text(json.dumps(dict(rows="tbody tr", key="id", fields=fields)))
    html = path / "table.html"
    html.write_text(document(range(4), 0))
    if run(recorder, "record", html, "--schema", "schema.json", "--output", "saved.json").returncode:
        raise SystemExit("Could not establish the baseline")
    summary = {}
    for mode, flags in [("strict", []), ("recover", ["--recover-at", "75"])]:
        counts = Counter(correct=0, wrong=0, withheld=0)
        for shift, order in enumerate(permutations(range(4)), 1):
            html.write_text(document(order, shift))
            result = run(reader, "extract", html, "--baseline", "saved.json", *flags)
            rows = json.loads(result.stdout)
            if len(rows) != 3 or {row["key"] for row in rows} != set(KEYS):
                raise SystemExit(f"Row mismatch at {order}")
            missing = False
            for row in rows:
                if row["data"]["id"] != row["key"]:
                    raise SystemExit("Changed row identity")
                for column, field in enumerate(FIELDS):
                    expect = 1000 + shift + 50 * KEYS.index(row["key"]) + column * 5
                    value = row["data"][field]
                    if value is None:
                        counts["withheld"] += 1
                        missing = True
                    elif type(value) is int and value == expect:
                        counts["correct"] += 1
                    else:
                        counts["wrong"] += 1
            if result.returncode != int(missing):
                raise SystemExit(f"Unexpected exit code for {order}")
        summary[mode] = dict(counts)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader", type=Path)
    parser.add_argument("--recorder", type=Path, help="write the baseline with an older build")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        results = measure(args.reader.resolve(), (args.recorder or args.reader).resolve(), Path(tmp))
    print(json.dumps(results, indent=2))
    if args.check and (results["strict"]["wrong"] or results["strict"]["correct"] < 72
                       or results["recover"]["correct"] != 288):
        raise SystemExit("Review column identity and missing fields")
