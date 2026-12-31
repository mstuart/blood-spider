"""Count supported queries separately from wrong values. Use a trusted CLI."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess

from lxml import etree, html

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "scripts/xpath_positions.py"
cases = runpy.run_path(str(SOURCE))
PAGES = cases["PAGES"]


def batch(binary, query, pages):
    frames = "".join(json.dumps(p) + "\n" for p in pages)
    proc = subprocess.run([binary, "batch", "xpath", query], input=frames, capture_output=True,
                          text=True, timeout=15)
    if proc.returncode == 2 and not proc.stdout:
        return [None] * len(pages)
    if proc.returncode:
        raise ValueError(f"unexpected process failure: {proc.stderr[:200]}")
    rows = [json.loads(line) for line in proc.stdout.splitlines()]
    if len(rows) != len(pages) or any(r.get("ok") is not True for r in rows):
        raise ValueError(f"unexpected frame for {query}")
    return [r["values"] for r in rows]


def measure(binary):
    version = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
    rows = []
    roots = [html.fromstring(page) for page in PAGES]
    counts = Counter(match=0, wrong=0, unsupported=0)
    for query in cases["expressions"]():
        expected = [root.xpath(query) for root in roots]
        actual = batch(binary, query, PAGES)
        for prediction, reference in zip(actual, expected, strict=True):
            if prediction is None:
                counts["unsupported"] += 1
            else:
                counts["match" if prediction == reference else "wrong"] += 1
        rows.append({"query": query, "expected": expected, "actual": actual})
    return dict(version=version, sha256=sha256(binary.read_bytes()).hexdigest(),
                counts=counts, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    args = parser.parse_args()
    report = dict(lxml=etree.LXML_VERSION, fixture=sha256(SOURCE.read_bytes()).hexdigest(),
                  pages=len(PAGES), before=measure(args.old.resolve(strict=True)),
                  after=measure(args.new.resolve(strict=True)))
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
