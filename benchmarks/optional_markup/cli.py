"""Check opt-in batch selectors against Cheerio and lxml, and replay a previous CLI."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import cases, cheerio, reference


def collect(binary, rows, mode, repair):
    groups = defaultdict(list)
    for i, (_, _, css, path) in enumerate(rows):
        groups[css if mode == "css" else path].append(i)
    result = [None] * len(rows)
    for selector, positions in groups.items():
        data = "".join(json.dumps(rows[i][1]) + "\n" for i in positions)
        args = [binary, "batch", mode, selector]
        if repair:
            args.append("--repair-html")
        proc = subprocess.run(args, input=data.encode(), capture_output=True, timeout=15, check=True)
        for i, line in zip(positions, proc.stdout.splitlines(), strict=True):
            reply = json.loads(line)
            if reply.get("ok") is not True:
                raise ValueError(f"batch failed on input {i}")
            result[i] = reply["values"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    rows = list(cases())
    refs = {
        "cheerio": cheerio(rows),
        "lxml": [reference(page, path) for _, page, _, path in rows],
    }
    if len(rows) != 64:
        raise ValueError("unexpected number of markup cases")
    differences = [page for (_, page, _, _), a, b in zip(rows, refs["cheerio"], refs["lxml"], strict=True)
                   if a != b]
    if differences != ["<dl><dt>A<dt>B<dt>C</dl>", "<dl><dd>A<dd>B<dd>C</dl>"]:
        raise ValueError(f"review reference differences: {differences}")
    for mode in ("css", "xpath"):
        before = collect(args.previous.resolve(strict=True), rows, mode, False)
        default = collect(args.candidate.resolve(strict=True), rows, mode, False)
        repaired = collect(args.candidate.resolve(strict=True), rows, mode, True)
        if before != default:
            raise ValueError(f"default {mode} values changed")
        print(mode, "default matched previous on", len(rows), "pages")
        for name, ref in refs.items():
            for label, values in [("default", default), ("repaired", repaired)]:
                matched = sum(a == b for a, b in zip(ref, values, strict=True))
                print(mode, label, name, matched, "of", len(rows))
        for (group, page, _, _), legacy, current, wanted in zip(rows, default, repaired, refs["cheerio"], strict=True):
            if current != wanted or (legacy == wanted) != (group == "control"):
                raise ValueError(f"unexpected {mode} outcome for {page}")


if __name__ == "__main__":
    main()
